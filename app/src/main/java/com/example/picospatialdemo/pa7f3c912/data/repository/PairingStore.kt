package com.example.picospatialdemo.pa7f3c912.data.repository

import android.content.Context
import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class PairedCredential(
    val token: String,
    val hostId: String = "",
    val certFingerprint: String = "",
)

interface PairingStore {
    val deviceId: String
    val deviceName: String
    fun get(serverUrl: String): PairedCredential?
    fun findByHostId(hostId: String): PairedCredential? = null
    fun save(serverUrl: String, credential: PairedCredential)
    fun remove(serverUrl: String)
}

internal object PairingCrypto {
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val IV_BYTES = 12
    private const val TAG_BITS = 128

    fun urlKey(serverUrl: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
            .digest(serverUrl.trim().lowercase().toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }

    fun encrypt(key: SecretKey, plain: ByteArray, ivOverride: ByteArray? = null): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        if (ivOverride != null) {
            cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(TAG_BITS, ivOverride))
        } else {
            cipher.init(Cipher.ENCRYPT_MODE, key)
        }
        val iv = cipher.iv
        require(iv.size in 1..255) { "Unexpected GCM IV length" }
        val ciphertext = cipher.doFinal(plain)
        val packed = ByteArray(1 + iv.size + ciphertext.size)
        packed[0] = iv.size.toByte()
        iv.copyInto(packed, destinationOffset = 1)
        ciphertext.copyInto(packed, destinationOffset = 1 + iv.size)
        return Base64.getEncoder().encodeToString(packed)
    }

    fun decrypt(key: SecretKey, encoded: String): ByteArray? = runCatching {
        val packed = Base64.getDecoder().decode(encoded)
        if (packed.size < 2) return null
        val ivLen = packed[0].toInt() and 0xFF
        if (ivLen <= 0 || packed.size <= 1 + ivLen) return null
        val iv = packed.copyOfRange(1, 1 + ivLen)
        val ciphertext = packed.copyOfRange(1 + ivLen, packed.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(TAG_BITS, iv))
        cipher.doFinal(ciphertext)
    }.getOrNull()

    fun encodeCredential(credential: PairedCredential): ByteArray {
        require(credential.token.isNotBlank()) { "Token must not be blank" }
        require('\n' !in credential.hostId && '\r' !in credential.hostId) { "Invalid hostId" }
        require('\n' !in credential.token && '\r' !in credential.token) { "Invalid token" }
        require('\n' !in credential.certFingerprint && '\r' !in credential.certFingerprint) { "Invalid fingerprint" }
        return if (credential.certFingerprint.isNotEmpty()) {
            "${credential.hostId}\n${credential.token}\n${credential.certFingerprint}"
        } else {
            "${credential.hostId}\n${credential.token}"
        }.toByteArray(Charsets.UTF_8)
    }

    fun decodeCredential(bytes: ByteArray): PairedCredential? {
        val text = bytes.toString(Charsets.UTF_8)
        val parts = text.split('\n')
        if (parts.size !in 2..3) return null
        val hostId = parts[0]
        val token = parts[1]
        val fingerprint = parts.getOrNull(2).orEmpty()
        if (token.isBlank() || '\r' in hostId || '\r' in token || '\r' in fingerprint) return null
        return PairedCredential(token = token, hostId = hostId, certFingerprint = fingerprint)
    }

    fun randomIv(): ByteArray = ByteArray(IV_BYTES).also { SecureRandom().nextBytes(it) }
}

class InMemoryPairingStore(
    override val deviceId: String = UUID.randomUUID().toString().replace("-", ""),
    override val deviceName: String = "PICO Space Pro",
) : PairingStore {
    private val map = LinkedHashMap<String, PairedCredential>()

    @Synchronized override fun get(serverUrl: String): PairedCredential? =
        map[PairingCrypto.urlKey(serverUrl)]

    @Synchronized override fun findByHostId(hostId: String): PairedCredential? =
        if (hostId.isBlank()) null else map.values.firstOrNull { it.hostId == hostId }

    @Synchronized override fun save(serverUrl: String, credential: PairedCredential) {
        map[PairingCrypto.urlKey(serverUrl)] = credential
    }

    @Synchronized override fun remove(serverUrl: String) {
        map.remove(PairingCrypto.urlKey(serverUrl))
    }
}

class AndroidPairingStore(context: Context) : PairingStore {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    override val deviceId: String by lazy {
        val existing = prefs.getString(KEY_DEVICE_ID, null)
        if (!existing.isNullOrBlank() && existing.length in 16..64) {
            existing
        } else {
            val fresh = UUID.randomUUID().toString().replace("-", "")
            prefs.edit().putString(KEY_DEVICE_ID, fresh).apply()
            fresh
        }
    }

    override val deviceName: String =
        Build.MODEL?.trim()?.takeIf { it.isNotBlank() }?.take(48) ?: "PICO Space Pro"

    private fun getOrCreateKey(): SecretKey? = runCatching {
        val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        (keyStore.getKey(KEY_ALIAS, null) as? SecretKey) ?: run {
            val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
            val spec = KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
            generator.init(spec)
            generator.generateKey()
        }
    }.getOrNull()

    @Synchronized override fun get(serverUrl: String): PairedCredential? {
        val encoded = prefs.getString(KEY_CRED_PREFIX + PairingCrypto.urlKey(serverUrl), null) ?: return null
        val key = getOrCreateKey() ?: return null
        val plain = PairingCrypto.decrypt(key, encoded) ?: return null
        return PairingCrypto.decodeCredential(plain)
    }

    @Synchronized override fun findByHostId(hostId: String): PairedCredential? {
        if (hostId.isBlank()) return null
        val key = getOrCreateKey() ?: return null
        return prefs.all.entries
            .asSequence()
            .filter { it.key.startsWith(KEY_CRED_PREFIX) }
            .mapNotNull { it.value as? String }
            .mapNotNull { PairingCrypto.decrypt(key, it) }
            .mapNotNull { PairingCrypto.decodeCredential(it) }
            .firstOrNull { it.hostId == hostId }
    }

    @Synchronized override fun save(serverUrl: String, credential: PairedCredential) {
        val key = getOrCreateKey() ?: return
        val encoded = runCatching {
            PairingCrypto.encrypt(key, PairingCrypto.encodeCredential(credential))
        }.getOrNull() ?: return
        prefs.edit().putString(KEY_CRED_PREFIX + PairingCrypto.urlKey(serverUrl), encoded).apply()
    }

    @Synchronized override fun remove(serverUrl: String) {
        prefs.edit().remove(KEY_CRED_PREFIX + PairingCrypto.urlKey(serverUrl)).apply()
    }

    companion object {
        const val PREFS_NAME = "pairing_secure"
        private const val ANDROID_KEYSTORE = "AndroidKeyStore"
        private const val KEY_ALIAS = "vr_companion_pairing_v1"
        private const val KEY_DEVICE_ID = "device_id"
        private const val KEY_CRED_PREFIX = "cred_"
    }
}
