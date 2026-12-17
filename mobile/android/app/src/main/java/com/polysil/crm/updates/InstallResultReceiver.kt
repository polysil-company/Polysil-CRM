package com.polysil.crm.updates

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build

/** APP-017 · Where the plugin hears what Android did with an update. */
object InstallResults {
    @Volatile
    var listener: ((status: String, message: String?) -> Unit)? = null
}

/**
 * APP-017 · Android's answer to an update session. When Android needs the user to confirm, it
 * hands back its "Update?" screen, which is opened here. Every other answer goes to the web app as
 * `installResult`: `failed` with Android's message, or `cancelled` when the user said no. On
 * success Android replaces the app and restarts it, so nothing is left to tell.
 */
class InstallResultReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                val confirm = confirmationOf(intent)
                if (confirm == null) {
                    InstallResults.listener?.invoke("failed", "Android didn't ask to confirm the update.")
                    return
                }
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(confirm)
                InstallResults.listener?.invoke("confirming", null)
            }
            PackageInstaller.STATUS_SUCCESS -> InstallResults.listener?.invoke("installed", null)
            PackageInstaller.STATUS_FAILURE_ABORTED -> InstallResults.listener?.invoke("cancelled", null)
            else -> InstallResults.listener?.invoke(
                "failed",
                intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "Android refused the update ($status).",
            )
        }
    }

    private fun confirmationOf(intent: Intent): Intent? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent.getParcelableExtra(Intent.EXTRA_INTENT)
        }
}
