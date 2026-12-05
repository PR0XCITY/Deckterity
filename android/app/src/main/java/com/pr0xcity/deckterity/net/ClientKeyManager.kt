package com.pr0xcity.deckterity.net

import com.pr0xcity.deckterity.crypto.ClientKeyStore
import java.net.Socket
import java.security.Principal
import java.security.PrivateKey
import java.security.cert.X509Certificate
import javax.net.ssl.SSLEngine
import javax.net.ssl.X509ExtendedKeyManager

class ClientKeyManager(private val key: PrivateKey, ct: X509Certificate) : X509ExtendedKeyManager() {
    private val chain = arrayOf(ct)

    override fun chooseClientAlias(kt: Array<out String>?, iu: Array<out Principal>?, sk: Socket?): String? =
        aliasFor(kt)

    override fun chooseEngineClientAlias(kt: Array<out String>?, iu: Array<out Principal>?, en: SSLEngine?): String? =
        aliasFor(kt)

    override fun getClientAliases(kt: String?, iu: Array<out Principal>?): Array<String>? =
        if (kt == KEY_TYPE) arrayOf(ALIAS) else null

    override fun getCertificateChain(al: String?): Array<X509Certificate>? =
        if (al == ALIAS) chain.copyOf() else null

    override fun getPrivateKey(al: String?): PrivateKey? = if (al == ALIAS) key else null

    override fun chooseServerAlias(kt: String?, iu: Array<out Principal>?, sk: Socket?): String? = null

    override fun getServerAliases(kt: String?, iu: Array<out Principal>?): Array<String>? = null

    private fun aliasFor(kt: Array<out String>?): String? = if (kt?.contains(KEY_TYPE) == true) ALIAS else null

    companion object {
        private const val ALIAS = ClientKeyStore.ALIAS
        private const val KEY_TYPE = "EC"
    }
}
