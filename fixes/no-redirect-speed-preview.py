import re
from pathlib import Path

root = Path("_project/app/src/main/java/com/commute/app")
overlay_path = root / "service/OverlayService.kt"
gps_path = root / "ui/screens/GpsModScreen.kt"
dash_path = root / "ui/screens/DashboardActivity.kt"
manifest_path = root.parents[3] / "AndroidManifest.xml"

# The floating menu must stay in the overlay and must not start MainActivity.
overlay = overlay_path.read_text()
overlay = overlay.replace("import com.commute.app.EXTRA_START_SCREEN\n", "")
overlay = overlay.replace("import com.commute.app.MainActivity\n", "")
old_actions = '''        addAction(root, "OPEN DASHBOARD") { openDashboard() }
        addAction(root, "PARK ANYWHERE") { openCommuteScreen("gps_mod") }
        addAction(root, "ALL MODS") { openCommuteScreen("mod_settings") }
        addAction(root, "DEBUG LOG") { openCommuteScreen("debug_log") }
        addAction(root, "VEHICLE INFO") { openCommuteScreen("vehicle_info") }
'''
new_actions = '''        addAction(root, "OPEN DASHBOARD") { openDashboard() }
        addLocationPreviewToggle(root)
'''
if old_actions not in overlay:
    raise SystemExit("Floating menu action list not found")
overlay = overlay.replace(old_actions, new_actions, 1)
overlay, count = re.subn(
    r"\n    private fun openCommuteScreen\(route: String\) \{.*?\n    \}\n\n    private fun dp",
    "\n    private fun dp",
    overlay,
    count=1,
    flags=re.S,
)
if count != 1:
    raise SystemExit("Could not remove MainActivity redirect handler")

helper = '''
    private fun addLocationPreviewToggle(root: LinearLayout) {
        val preferences = getSharedPreferences(LOCATION_PREVIEW_PREFS, Context.MODE_PRIVATE)
        val enabled = preferences.getBoolean(LOCATION_PREVIEW_ENABLED, false)
        val label = if (enabled) "PARK ANYWHERE PREVIEW  ·  ON" else "PARK ANYWHERE PREVIEW  ·  OFF"
        addAction(root, label) {
            val next = !preferences.getBoolean(LOCATION_PREVIEW_ENABLED, false)
            preferences.edit().putBoolean(LOCATION_PREVIEW_ENABLED, next).apply()
            CommuteLogger.info("LocationPreview", "Commute-only location preview " + if (next) "enabled" else "disabled")
            renderExpanded()
        }
    }

'''
marker = "    private fun attachDrag(view: View, root: View, onTap: (() -> Unit)?) {"
if marker not in overlay:
    raise SystemExit("Overlay helper insertion point not found")
overlay = overlay.replace(marker, helper + marker, 1)
overlay = overlay.replace(
    '        private const val PREF_AUTO_VOI = "auto_show_voi"\n',
    '        private const val PREF_AUTO_VOI = "auto_show_voi"\n        private const val LOCATION_PREVIEW_PREFS = "commute_location_preview"\n        private const val LOCATION_PREVIEW_ENABLED = "enabled"\n',
    1,
)
overlay_path.write_text(overlay)

# Remove the system-wide mock provider. The selected pin remains persistently
# stored by SettingsStore and is shown only in Commute's own preview.
gps = gps_path.read_text()
start = gps.find("    val lifecycleOwner = LocalLifecycleOwner.current")
end = gps.find("    Column(\n        modifier = Modifier\n            .fillMaxSize()", start)
if start < 0 or end < 0:
    raise SystemExit("GPS screen state/effect section not found")
replacement = '''    var showSaveDialog by remember { mutableStateOf(false) }
    var saveName by remember { mutableStateOf("") }
    val previewPreferences = remember {
        context.getSharedPreferences("commute_location_preview", android.content.Context.MODE_PRIVATE)
    }
    var previewEnabled by remember {
        mutableStateOf(previewPreferences.getBoolean("enabled", false))
    }
    DisposableEffect(previewPreferences) {
        val listener = android.content.SharedPreferences.OnSharedPreferenceChangeListener { prefs, key ->
            if (key == "enabled") previewEnabled = prefs?.getBoolean("enabled", false) ?: false
        }
        previewPreferences.registerOnSharedPreferenceChangeListener(listener)
        onDispose { previewPreferences.unregisterOnSharedPreferenceChangeListener(listener) }
    }

    var latText by remember(state.selectedPin) {
        mutableStateOf(state.selectedPin?.let { fmt(it.latitude) } ?: "")
    }
    var lngText by remember(state.selectedPin) {
        mutableStateOf(state.selectedPin?.let { fmt(it.longitude) } ?: "")
    }
    var inputError by remember { mutableStateOf(false) }
    val currentPin by rememberUpdatedState(state.selectedPin)

'''
gps = gps[:start] + replacement + gps[end:]
gps = gps.replace(
    '            onBack  = { viewModel.setMockActive(false); onBack() },',
    '            onBack  = onBack,',
    1,
)
gps = gps.replace(
    '                    label  = if (state.mockActive) "MOCK ACTIVE" else "MOCK OFF",\n                    active = state.mockActive,',
    '                    label  = if (previewEnabled) "PREVIEW ON" else "PREVIEW OFF",\n                    active = previewEnabled,',
    1,
)
gps = gps.replace("state.mockActive", "previewEnabled")
gps = gps.replace("viewModel.setMockActive(false); ", "")
gps = gps.replace("viewModel.setMockActive(false)", "")
# Old mock-provider code must be absent; build workflow asserts the injection call is gone.

top_marker = '''        )

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(Surface1)'''
top_addition = '''        )

        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text("Park Anywhere preview", color = TextPrimary, style = MaterialTheme.typography.titleSmall)
                Text(
                    "Uses your saved pin inside Commute only; Voi and device GPS stay unchanged.",
                    color = IconGrey,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            androidx.compose.material3.Switch(
                checked = previewEnabled,
                onCheckedChange = { enabled ->
                    previewPreferences.edit().putBoolean("enabled", enabled).apply()
                    previewEnabled = enabled
                },
            )
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(Surface1)'''
if top_marker not in gps:
    raise SystemExit("Could not insert GPS preview toggle")
gps = gps.replace(top_marker, top_addition, 1)

dev_start = gps.find("            OutlinedButton(\n                onClick = {", gps.find('Text("Tap anywhere on the map'))
if dev_start < 0:
    raise SystemExit("Developer options button start not found")
dev_end_marker = '            Spacer(Modifier.height(12.dp))'
dev_end = gps.find(dev_end_marker, dev_start)
if dev_end < 0:
    raise SystemExit("Developer options button end not found")
dev_replacement = '''            Text(
                "Your last selected pin is saved automatically. Preview mode changes this screen only.",
                style = MaterialTheme.typography.bodySmall,
                color = IconGrey,
            )
'''
gps = gps[:dev_start] + dev_replacement + gps[dev_end:]

for line in [
    "import android.location.Location\n",
    "import android.location.LocationManager\n",
    "import android.os.SystemClock\n",
    "import android.content.Intent\n",
    "import android.provider.Settings\n",
    "import androidx.compose.runtime.LaunchedEffect\n",
    "import androidx.lifecycle.Lifecycle\n",
    "import androidx.lifecycle.LifecycleEventObserver\n",
    "import androidx.lifecycle.compose.LocalLifecycleOwner\n",
    "import kotlinx.coroutines.delay\n",
    "import kotlinx.coroutines.isActive\n",
]:
    gps = gps.replace(line, "")
gps_path.write_text(gps)

# Use phone location speed when supplied by Android, with distance/time fallback.
dash = dash_path.read_text()
old_location = '''        override fun onLocationChanged(location: Location) {
            speedMs.value  = if (location.hasSpeed()) location.speed else 0f
            hasSignal.value = true
            isStale.value   = false
            lastLocationElapsed = SystemClock.elapsedRealtime()
            CommuteLogger.gps("Dashboard", "Speed: %.1f mph".format(speedMs.value * 2.237f))
        }'''
new_location = '''        override fun onLocationChanged(location: Location) {
            val previous = previousSpeedLocation
            val elapsedSeconds = if (previous != null && location.elapsedRealtimeNanos > previous.elapsedRealtimeNanos) {
                (location.elapsedRealtimeNanos - previous.elapsedRealtimeNanos) / 1_000_000_000f
            } else {
                0f
            }
            val distanceSpeed = if (previous != null && elapsedSeconds in 0.25f..10f) {
                previous.distanceTo(location) / elapsedSeconds
            } else {
                0f
            }
            val reportedSpeed = if (location.hasSpeed() && location.speed.isFinite() && location.speed >= 0f) {
                location.speed
            } else {
                distanceSpeed
            }
            speedMs.value = reportedSpeed.coerceIn(0f, 40f)
            previousSpeedLocation = Location(location)
            hasSignal.value = true
            isStale.value = false
            lastLocationElapsed = SystemClock.elapsedRealtime()
            CommuteLogger.gps("Dashboard", "Phone GPS speed: %.1f mph".format(speedMs.value * 2.2369363f))
        }'''
if old_location not in dash:
    raise SystemExit("Dashboard location callback not found")
dash = dash.replace(old_location, new_location, 1)
dash = dash.replace(
    '    private var lastLocationElapsed = 0L\n',
    '    private var lastLocationElapsed = 0L\n    private var previousSpeedLocation: Location? = null\n',
    1,
)
old_updates = '''            val lm = getSystemService(LOCATION_SERVICE) as LocationManager
            lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000L, 0f, locationListener)
            CommuteLogger.info("Dashboard", "GPS speed updates requested")'''
new_updates = '''            val lm = getSystemService(LOCATION_SERVICE) as LocationManager
            val gpsEnabled = try { lm.isProviderEnabled(LocationManager.GPS_PROVIDER) } catch (_: Exception) { false }
            val provider = if (gpsEnabled) LocationManager.GPS_PROVIDER else LocationManager.NETWORK_PROVIDER
            val providerEnabled = try { lm.isProviderEnabled(provider) } catch (_: Exception) { false }
            if (!providerEnabled) {
                hasSignal.value = false
                isStale.value = true
                CommuteLogger.warn("Dashboard", "No enabled phone location provider is available")
                return
            }
            lm.requestLocationUpdates(provider, 500L, 0f, locationListener)
            val lastKnown = try { lm.getLastKnownLocation(provider) } catch (_: Exception) { null }
            if (lastKnown != null && System.currentTimeMillis() - lastKnown.time < 15_000L) {
                locationListener.onLocationChanged(lastKnown)
            }
            CommuteLogger.info("Dashboard", "Phone speedometer using " + provider + " location updates")'''
if old_updates not in dash:
    raise SystemExit("Dashboard GPS update request not found")
dash = dash.replace(old_updates, new_updates, 1)
dash = dash.replace(
    '            lm.removeUpdates(locationListener)\n',
    '            lm.removeUpdates(locationListener)\n            previousSpeedLocation = null\n',
    1,
)
dash_path.write_text(dash)

# Make the dashboard a separate Android task so Back returns to the app
# underneath (usually Voi) instead of revealing Commute's main screen.
manifest = manifest_path.read_text()
match = re.search(r'<activity\b(?=[^>]*android:name="[^"]*DashboardActivity")[^>]*>', manifest)
if not match:
    raise SystemExit("DashboardActivity manifest declaration not found")
tag = match.group(0)
if "android:taskAffinity=" not in tag:
    insertion = ' android:taskAffinity="com.commute.companion.dashboard" android:launchMode="singleTask"'
    if tag.endswith("/>"):
        tag = tag[:-2] + insertion + " />"
    else:
        tag = tag[:-1] + insertion + ">"
    manifest = manifest[:match.start()] + tag + manifest[match.end():]
manifest_path.write_text(manifest)

# Keep the Mods tab and floating menu on the same persistent Park Anywhere switch.
mods_path = root / "ui/screens/ModSettingsScreen.kt"
mods = mods_path.read_text()
if "import androidx.compose.ui.platform.LocalContext" not in mods:
    mods = mods.replace(
        "import androidx.compose.ui.Modifier\n",
        "import androidx.compose.ui.Modifier\nimport androidx.compose.ui.platform.LocalContext\n",
        1,
    )
state_line = "    val state by viewModel.state.collectAsState()\n"
state_addition = """    val state by viewModel.state.collectAsState()
    val context = LocalContext.current
    val previewPreferences = remember {
        context.getSharedPreferences("commute_location_preview", android.content.Context.MODE_PRIVATE)
    }
    var previewEnabled by remember { mutableStateOf(previewPreferences.getBoolean("enabled", false)) }
    DisposableEffect(previewPreferences) {
        val listener = android.content.SharedPreferences.OnSharedPreferenceChangeListener { prefs, key ->
            if (key == "enabled") previewEnabled = prefs?.getBoolean("enabled", false) ?: false
        }
        previewPreferences.registerOnSharedPreferenceChangeListener(listener)
        onDispose { previewPreferences.unregisterOnSharedPreferenceChangeListener(listener) }
    }
"""
if state_line not in mods:
    raise SystemExit("Mods screen state insertion point not found")
mods = mods.replace(state_line, state_addition, 1)
mods = mods.replace("toggled     = state.gpsModEnabled,", "toggled     = previewEnabled,", 1)
mods = mods.replace(
    "onToggle    = { viewModel.setGpsMod(it) },",
    'onToggle    = { enabled -> previewPreferences.edit().putBoolean("enabled", enabled).apply(); previewEnabled = enabled },',
    1,
)
mods = mods.replace("onNavigate  = { if (state.gpsModEnabled) onGps() },", "onNavigate  = { if (previewEnabled) onGps() },", 1)
mods_path.write_text(mods)

print("Applied direct overlay actions, in-app location preview, phone GPS speedometer, and separate dashboard task.")
