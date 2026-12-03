package com.polysil.crm.files

import android.content.ActivityNotFoundException
import android.content.ContentValues
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64
import androidx.annotation.RequiresApi
import androidx.core.content.FileProvider
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import java.io.File
import java.util.concurrent.Executors

/**
 * APP-016 · Saves a file the web app downloaded (Download Excel, an exported report, a PDF).
 *
 * The web app saves a file by clicking a `blob:` link with `download`, which a browser saves but
 * Android's web view ignores: in the app, every download did nothing. The page hands the file's
 * bytes here instead. On Android 10 and later it goes to Downloads/Polysil through MediaStore,
 * with no storage permission; before that, to the app's own files, shared from there. Then the
 * phone's own app for the file opens it, or the share sheet when there is none.
 */
@CapacitorPlugin(name = "PolysilFiles")
class FilesPlugin : Plugin() {
    private val io = Executors.newSingleThreadExecutor()

    @PluginMethod
    fun save(call: PluginCall) {
        val name = safeName(call.getString("name"))
        val mimeType = call.getString("mimeType")?.takeIf { it.isNotBlank() } ?: "application/octet-stream"
        val base64 = call.getString("base64")
        if (base64 == null) {
            call.reject("No file to save.", "no_file")
            return
        }
        io.execute {
            try {
                val bytes = Base64.decode(base64, Base64.DEFAULT)
                val uri = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    saveToDownloads(name, mimeType, bytes)
                } else {
                    saveToAppFiles(name, bytes)
                }
                val opened = open(uri, mimeType)
                val result = JSObject()
                result.put("savedTo", if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) "downloads" else "app")
                result.put("opened", opened)
                call.resolve(result)
            } catch (error: Exception) {
                call.reject("The file couldn't be saved.", "save_failed", error)
            }
        }
    }

    /** Android 10+: Downloads/Polysil, visible in the Files app, no permission needed. */
    @RequiresApi(Build.VERSION_CODES.Q)
    private fun saveToDownloads(name: String, mimeType: String, bytes: ByteArray): Uri {
        val resolver = context.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name)
            put(MediaStore.Downloads.MIME_TYPE, mimeType)
            put(MediaStore.Downloads.RELATIVE_PATH, "${Environment.DIRECTORY_DOWNLOADS}/Polysil")
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: throw IllegalStateException("Downloads refused the file")
        resolver.openOutputStream(uri)?.use { it.write(bytes) }
            ?: throw IllegalStateException("Downloads gave no stream")
        values.clear()
        values.put(MediaStore.Downloads.IS_PENDING, 0)
        resolver.update(uri, values, null, null)
        return uri
    }

    /** Android 7 to 9: the app's own external files, shared through the app's FileProvider. */
    private fun saveToAppFiles(name: String, bytes: ByteArray): Uri {
        val folder = context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: context.filesDir
        val file = File(folder, name)
        file.writeBytes(bytes)
        return FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
    }

    /** Opens the file in the phone's app for it; with none, offers the share sheet. */
    private fun open(uri: Uri, mimeType: String): Boolean {
        val view = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, mimeType)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            activity.startActivity(view)
            true
        } catch (_: ActivityNotFoundException) {
            val share = Intent(Intent.ACTION_SEND).apply {
                type = mimeType
                putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            try {
                activity.startActivity(
                    Intent.createChooser(share, null).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
                true
            } catch (_: ActivityNotFoundException) {
                false
            }
        }
    }

    /** A plain file name: no folders, nothing Android's storage refuses, never empty. */
    private fun safeName(raw: String?): String {
        val cleaned = raw.orEmpty().substringAfterLast('/').replace(Regex("[\\\\:*?\"<>|\\u0000-\\u001f]"), "_").trim()
        return cleaned.ifEmpty { "polysil-download" }.take(120)
    }
}
