package com.polysil.crm.updates.core

import java.io.InputStream
import java.net.URI
import java.security.MessageDigest

/**
 * APP-017 · The checks an update passes before Android is asked to install it: plain Kotlin, so
 * they run in unit tests without a phone.
 */

/** Only an https link to a host, never a file, a plain http link or something unparsable. */
fun isAllowedApkUrl(url: String): Boolean {
    val uri = try {
        URI(url)
    } catch (_: Exception) {
        return false
    }
    return uri.scheme.equals("https", ignoreCase = true) && !uri.host.isNullOrBlank()
}

/** A SHA-256 written as 64 hex digits, either case. */
fun isSha256Hex(value: String): Boolean = value.length == 64 && value.all { it.isDigit() || it.lowercaseChar() in 'a'..'f' }

/** The stream's SHA-256 as 64 lowercase hex digits. Reads it to the end; the caller closes it. */
fun sha256Hex(stream: InputStream): String {
    val digest = MessageDigest.getInstance("SHA-256")
    val buffer = ByteArray(64 * 1024)
    while (true) {
        val read = stream.read(buffer)
        if (read < 0) break
        digest.update(buffer, 0, read)
    }
    return digest.digest().joinToString("") { "%02x".format(it) }
}

/** The release's checksum against the file's, ignoring case. */
fun sameDigest(expected: String, actual: String): Boolean = expected.equals(actual, ignoreCase = true)

/** Whole per cent downloaded, 0 to 100; -1 when the size isn't known. */
fun percentOf(done: Long, total: Long): Int =
    if (total <= 0) -1 else ((done.coerceAtMost(total) * 100) / total).toInt()

/**
 * Only a newer build of this same app is installed: another package, or a version that isn't
 * newer, is refused before Android sees it (Android would refuse another signing key itself).
 */
fun isUpgradeOf(
    installedPackage: String,
    installedVersionCode: Long,
    apkPackage: String?,
    apkVersionCode: Long?,
): Boolean = apkPackage == installedPackage && apkVersionCode != null && apkVersionCode > installedVersionCode
