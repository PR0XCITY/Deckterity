package com.pr0xcity.deckterity.ui

import android.app.Application
import android.os.Build
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.pr0xcity.deckterity.crypto.B64
import com.pr0xcity.deckterity.crypto.ClientKeyStore
import com.pr0xcity.deckterity.net.ClientKeyManager
import com.pr0xcity.deckterity.pair.DeviceName
import com.pr0xcity.deckterity.pair.InviteParser
import com.pr0xcity.deckterity.pair.PairFailure
import com.pr0xcity.deckterity.pair.PairInvite
import com.pr0xcity.deckterity.pair.PairState
import com.pr0xcity.deckterity.pair.PairingClient
import com.pr0xcity.deckterity.session.FirstFinder
import com.pr0xcity.deckterity.session.LanProbe
import com.pr0xcity.deckterity.session.LocalNetwork
import com.pr0xcity.deckterity.session.NsdFinder
import com.pr0xcity.deckterity.session.SessionClient
import com.pr0xcity.deckterity.session.Subnet
import com.pr0xcity.deckterity.store.PairedPc
import com.pr0xcity.deckterity.store.PairingStore
import com.pr0xcity.deckterity.store.pairingData
import java.io.ByteArrayInputStream
import java.security.GeneralSecurityException
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.launch

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val store = PairingStore(app.pairingData)
    private val keys = ClientKeyStore()
    private val net = LocalNetwork(app)
    private val probe = LanProbe(net, scan = true)
    private val finder = FirstFinder(listOf(LanProbe(net, scan = false), NsdFinder(app, net), probe))
    private val pairing = PairingClient(keys, DeviceName.from(Build.MODEL))
    private val pairedState = MutableStateFlow<PairedPc?>(null)
    private val readyState = MutableStateFlow(false)
    private val sessionState = MutableStateFlow<SessionClient?>(null)
    private var invite: PairInvite? = null
    private var pairJob: Job? = null

    val ready: StateFlow<Boolean> = readyState.asStateFlow()
    val paired: StateFlow<PairedPc?> = pairedState.asStateFlow()
    val pairState: StateFlow<PairState> = pairing.state
    val session: StateFlow<SessionClient?> = sessionState.asStateFlow()

    init {
        store.paired.onEach(::onStored).launchIn(viewModelScope)
        pairing.state.onEach(::onPairState).launchIn(viewModelScope)
    }

    fun onScanned(tx: String?) {
        if (tx == null) return
        val iv = InviteParser.parse(tx) ?: return pairing.reject(PairFailure.INVALID_CODE)
        stopSession()
        pairJob?.cancel()
        invite = iv
        pairing.connecting()
        pairJob = viewModelScope.launch(block = ::beginPairing)
    }

    fun forget() {
        pairJob?.cancel()
        pairing.cancel()
        stopSession()
        keys.delete()
        viewModelScope.launch(block = ::clearStore)
    }

    override fun onCleared() {
        pairJob?.cancel()
        pairing.cancel()
        stopSession()
    }

    private suspend fun onStored(pc: PairedPc?) {
        pairedState.value = pc
        readyState.value = true
        if (pc == null) return stopSession()
        if (pairing.state.value is PairState.Connecting || pairing.state.value is PairState.Confirm) return
        if (sessionState.value?.deviceId == pc.deviceId) return

        stopSession()
        val km = keyManager(pc) ?: return store.clear()
        val sc = SessionClient(pc, km, finder, store, net)
        sessionState.value = sc
        sc.start(viewModelScope)
    }

    @Suppress("UNUSED_PARAMETER")
    private suspend fun beginPairing(cs: CoroutineScope) {
        val iv = invite ?: return
        val h = pairHost(iv)
        pairing.start(iv, h, net.socketFactoryFor(h))
    }

    private suspend fun pairHost(iv: PairInvite): String {
        val cs = Subnet.pairCandidates(iv.hosts, net.lans())
        for (h in cs) if (probe.answers(h, iv.pairPort)) return h
        return probe.find("", iv.pairPort, 0)?.host ?: cs.first()
    }

    private suspend fun onPairState(ps: PairState) {
        when (ps) {
            is PairState.Paired -> store.save(ps.pc)
            is PairState.Failed -> recover()
            else -> Unit
        }
    }

    private suspend fun recover() {
        val pc = pairedState.value ?: return
        if (keys.privateKey() == null) return store.clear()
        onStored(pc)
    }

    private fun stopSession() {
        sessionState.value?.stop()
        sessionState.value = null
    }

    @Suppress("UNUSED_PARAMETER")
    private suspend fun clearStore(cs: CoroutineScope) {
        store.clear()
    }

    private fun keyManager(pc: PairedPc): ClientKeyManager? {
        val pk = keys.privateKey() ?: return null
        val der = B64.fromStd(pc.cert) ?: return null
        return try {
            val ct = CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(der))
            if (ct is X509Certificate) ClientKeyManager(pk, ct) else null
        } catch (e: GeneralSecurityException) {
            null
        }
    }
}
