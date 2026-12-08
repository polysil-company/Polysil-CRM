package com.polysil.crm.updates.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateChecksTest {
    @Test
    fun `takes only an https link to a host`() {
        assertTrue(isAllowedApkUrl("https://github.com/polysil-company/Polysil-CRM/releases/download/android-v0.1.5/app.apk"))
        assertFalse(isAllowedApkUrl("http://example.com/app.apk"))
        assertFalse(isAllowedApkUrl("file:///sdcard/app.apk"))
        assertFalse(isAllowedApkUrl("https:///no-host.apk"))
        assertFalse(isAllowedApkUrl("not a url"))
    }

    @Test
    fun `knows a SHA-256 and compares it without caring about case`() {
        val hello = sha256Hex("hello".byteInputStream())
        assertEquals("2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824", hello)
        assertTrue(isSha256Hex(hello.uppercase()))
        assertFalse(isSha256Hex("2cf24dba"))
        assertFalse(isSha256Hex("z".repeat(64)))
        assertTrue(sameDigest(hello.uppercase(), hello))
        assertFalse(sameDigest(hello, sha256Hex("hullo".byteInputStream())))
    }

    @Test
    fun `counts the download in whole per cent`() {
        assertEquals(0, percentOf(0, 200))
        assertEquals(50, percentOf(100, 200))
        assertEquals(100, percentOf(250, 200))
        assertEquals(-1, percentOf(100, -1))
    }

    @Test
    fun `installs only a newer build of this app`() {
        assertTrue(isUpgradeOf("com.polysil.crm", 5, "com.polysil.crm", 6))
        assertFalse(isUpgradeOf("com.polysil.crm", 5, "com.polysil.crm", 5))
        assertFalse(isUpgradeOf("com.polysil.crm", 5, "com.other.app", 9))
        assertFalse(isUpgradeOf("com.polysil.crm", 5, null, null))
    }
}
