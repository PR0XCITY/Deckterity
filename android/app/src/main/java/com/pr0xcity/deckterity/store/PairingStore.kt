package com.pr0xcity.deckterity.store

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.MutablePreferences
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.pr0xcity.deckterity.crypto.B64
import com.pr0xcity.deckterity.crypto.Pins
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

val Context.pairingData: DataStore<Preferences> by preferencesDataStore(name = "pairing")

class PairingStore(private val ds: DataStore<Preferences>) {
    val paired: Flow<PairedPc?> = ds.data.map(::readPairing)

    suspend fun save(pc: PairedPc) {
        ds.edit(PairingWriter(pc)::write)
    }

    suspend fun clear() {
        ds.edit(::clearPairing)
    }
}

private val HOST = stringPreferencesKey("host")
private val PORT = intPreferencesKey("port")
private val FP = stringPreferencesKey("fp")
private val PC_NAME = stringPreferencesKey("pc_name")
private val DEVICE_ID = stringPreferencesKey("device_id")
private val CERT = stringPreferencesKey("cert")

private class PairingWriter(private val pc: PairedPc) {
    fun write(mp: MutablePreferences) {
        mp[HOST] = pc.host
        mp[PORT] = pc.port
        mp[FP] = pc.fp
        mp[PC_NAME] = pc.pcName
        mp[DEVICE_ID] = pc.deviceId
        mp[CERT] = pc.cert
    }
}

private fun clearPairing(mp: MutablePreferences) {
    mp.clear()
}

private fun readPairing(pr: Preferences): PairedPc? {
    val fp = pr[FP] ?: return null
    if (B64.fromUrl(fp)?.size != Pins.SIZE) return null
    return PairedPc(
        host = pr[HOST] ?: return null,
        port = pr[PORT] ?: return null,
        fp = fp,
        pcName = pr[PC_NAME] ?: return null,
        deviceId = pr[DEVICE_ID] ?: return null,
        cert = pr[CERT] ?: return null,
    )
}
