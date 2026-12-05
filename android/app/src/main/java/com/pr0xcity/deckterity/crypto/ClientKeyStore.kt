package com.pr0xcity.deckterity.crypto

import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.KeyStoreException
import java.security.PrivateKey
import java.security.ProviderException
import java.security.PublicKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec

class ClientKeyStore {
    fun create(): PublicKey {
        delete()
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) generateWithFallback() else generate(false)
    }

    fun privateKey(): PrivateKey? = open().getKey(ALIAS, null) as? PrivateKey

    fun sign(d: ByteArray): ByteArray {
        val pk = privateKey() ?: throw KeyStoreException("client key missing")
        val sg = Signature.getInstance(SIGNATURE)
        sg.initSign(pk)
        sg.update(d)
        return sg.sign()
    }

    fun delete() {
        val ks = open()
        if (ks.containsAlias(ALIAS)) ks.deleteEntry(ALIAS)
    }

    private fun generateWithFallback(): PublicKey =
        try {
            generate(true)
        } catch (e: ProviderException) {
            generate(false)
        }

    private fun generate(sb: Boolean): PublicKey {
        val bd = KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN)
            .setAlgorithmParameterSpec(ECGenParameterSpec(CURVE))
            .setDigests(KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_NONE)
        if (sb && Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) bd.setIsStrongBoxBacked(true)

        val kg = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, PROVIDER)
        kg.initialize(bd.build())
        return kg.generateKeyPair().public
    }

    private fun open(): KeyStore {
        val ks = KeyStore.getInstance(PROVIDER)
        ks.load(null)
        return ks
    }

    companion object {
        const val ALIAS = "deckterity_client"
        private const val PROVIDER = "AndroidKeyStore"
        private const val CURVE = "secp256r1"
        private const val SIGNATURE = "SHA256withECDSA"
    }
}
