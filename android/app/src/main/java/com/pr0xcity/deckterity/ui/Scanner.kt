package com.pr0xcity.deckterity.ui

import androidx.activity.compose.ManagedActivityResultLauncher
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.runtime.Composable
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanIntentResult
import com.journeyapps.barcodescanner.ScanOptions

@Composable
fun rememberQrScanner(onScanned: (String?) -> Unit): ManagedActivityResultLauncher<ScanOptions, ScanIntentResult> =
    rememberLauncherForActivityResult(ScanContract()) { r -> onScanned(r.contents) }

fun qrScanOptions(): ScanOptions =
    ScanOptions()
        .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
        .setBeepEnabled(false)
        .setOrientationLocked(true)
        .setPrompt("")
