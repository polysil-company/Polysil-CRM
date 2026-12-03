package com.polysil.crm.updates

import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageInstaller
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.pm.PackageInfoCompat
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.polysil.crm.updates.core.isAllowedApkUrl
import com.polysil.crm.updates.core.isSha256Hex
import com.polysil.crm.updates.core.isUpgradeOf
import com.polysil.crm.updates.core.percentOf
import com.polysil.crm.updates.core.sameDigest
import com.polysil.crm.updates.core.sha256Hex
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * APP-017 · Installs a newer Polysil Sarthi over this one, when the user taps Install.
 *
 * The web app finds the release (`GET /app/android/latest`, BE-048) and passes its link and
 * SHA-256 here. This downloads it to the app's cache, checks the checksum, the package and that
 * it's newer, then hands it to Android's PackageInstaller. Android shows its own "Update?" step
 * unless the app installed its current version itself (`setRequireUserAction`); then it may
 * update without asking. The app restarts as the new version. Never called during a duty: the
 * web app waits for the duty to end, since replacing the app stops the tracker.
 */
@CapacitorPlugin(name = "PolysilUpdater")
class UpdaterPlugin : Plugin() {
    private val io = Executors.newSingleThreadExecutor()
    private val http = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()

    override fun load() {
        InstallResults.listener = { status, message ->
            val event = JSObject()
            event.put("status", status)
            if (message != null) event.put("message", message)
            notifyListeners("installResult", event)
        }
    }

    override fun handleOnDestroy() {
        InstallResults.listener = null
        super.handleOnDestroy()
    }

    /** The installed version: what the update check compares against. */
    @PluginMethod
    fun getVersion(call: PluginCall) {
        val info = context.packageManager.getPackageInfo(context.packageName, 0)
        val result = JSObject()
        result.put("versionCode", PackageInfoCompat.getLongVersionCode(info))
        result.put("versionName", info.versionName ?: "")
        call.resolve(result)
    }

    /** Whether the user has let this app install updates ("Install unknown apps"). */
    @PluginMethod
    fun canInstall(call: PluginCall) {
        val allowed = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.packageManager.canRequestPackageInstalls()
        } else {
            true
        }
        val result = JSObject()
        result.put("allowed", allowed)
        call.resolve(result)
    }

    /** Opens Android's "Install unknown apps" switch for this app. */
    @PluginMethod
    fun openInstallSettings(call: PluginCall) {
        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}"))
        } else {
            Intent(Settings.ACTION_SECURITY_SETTINGS)
        }
        activity.startActivity(intent)
        call.resolve()
    }

    /**
     * Downloads, checks and installs. Resolves once Android has the file: `{ status: "committed" }`.
     * What Android does next arrives as `installResult` events. Progress arrives as `progress`.
     */
    @PluginMethod
    fun install(call: PluginCall) {
        val url = call.getString("url").orEmpty()
        val sha256 = call.getString("sha256").orEmpty()
        val versionCode = call.getInt("versionCode")?.toLong() ?: 0L
        if (!isAllowedApkUrl(url) || !isSha256Hex(sha256) || versionCode <= 0) {
            call.reject("The update's details aren't valid.", "bad_release")
            return
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !context.packageManager.canRequestPackageInstalls()) {
            call.reject("Allow this app to install updates first.", "needs_permission")
            return
        }
        io.execute {
            val folder = File(context.cacheDir, "updates").apply { mkdirs() }
            folder.listFiles()?.forEach { it.delete() }
            val file = File(folder, "polysil-$versionCode.apk")
            try {
                download(url, file)
                val digest = file.inputStream().use { sha256Hex(it) }
                if (!sameDigest(sha256, digest)) {
                    file.delete()
                    call.reject("The download doesn't match the release.", "checksum_mismatch")
                    return@execute
                }
                if (!isNewerBuildOfThisApp(file)) {
                    file.delete()
                    call.reject("That file isn't a newer Polysil Sarthi.", "not_an_upgrade")
                    return@execute
                }
                commit(file)
                val result = JSObject()
                result.put("status", "committed")
                call.resolve(result)
            } catch (error: Exception) {
                file.delete()
                call.reject("The update couldn't be downloaded or installed.", "install_failed", error)
            }
        }
    }

    private fun download(url: String, file: File) {
        val request = Request.Builder().url(url).build()
        http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw IllegalStateException("HTTP ${response.code}")
            val body = response.body
            val total = body.contentLength()
            var done = 0L
            var lastPercent = -2
            body.byteStream().use { input ->
                file.outputStream().use { output ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        output.write(buffer, 0, read)
                        done += read
                        val percent = percentOf(done, total)
                        if (percent != lastPercent) {
                            lastPercent = percent
                            val event = JSObject()
                            event.put("percent", percent)
                            notifyListeners("progress", event)
                        }
                    }
                }
            }
        }
    }

    private fun isNewerBuildOfThisApp(file: File): Boolean {
        val manager = context.packageManager
        val installed = PackageInfoCompat.getLongVersionCode(manager.getPackageInfo(context.packageName, 0))
        val archive = manager.getPackageArchiveInfo(file.path, 0)
        return isUpgradeOf(
            context.packageName,
            installed,
            archive?.packageName,
            archive?.let { PackageInfoCompat.getLongVersionCode(it) },
        )
    }

    private fun commit(file: File) {
        val installer = context.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(context.packageName)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            // Android skips its prompt only when the app installed its current version itself.
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        }
        val sessionId = installer.createSession(params)
        installer.openSession(sessionId).use { session ->
            session.openWrite("base.apk", 0, file.length()).use { output ->
                file.inputStream().use { it.copyTo(output) }
                session.fsync(output)
            }
            val intent = Intent(context, InstallResultReceiver::class.java).setPackage(context.packageName)
            // Mutable: Android adds the session's status to it.
            val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE
            } else {
                PendingIntent.FLAG_UPDATE_CURRENT
            }
            val pending = PendingIntent.getBroadcast(context, sessionId, intent, flags)
            session.commit(pending.intentSender)
        }
    }
}
