import re
from pathlib import Path

root = Path("_project/app/src/main/java/com/commute/app")
service_path = root / "service/MockLocationService.kt"
manifest_path = root.parents[3] / "AndroidManifest.xml"
gps_path = root / "ui/screens/GpsModScreen.kt"
mods_path = root / "ui/screens/ModSettingsScreen.kt"
overlay_path = root / "service/OverlayService.kt"

service_content = r'''package com.commute.app.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.location.Criteria
import android.location.Location
import android.location.LocationManager
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import com.commute.app.util.CommuteLogger
import com.commute.app.util.SettingsKeys
import com.commute.app.util.dataStore
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.first

class MockLocationService : Service() {

    companion object {
        private const val CHANNEL_ID = "commute_mock_location"
        private const val NOTIFICATION_ID = 4207
        private const val PREFS = "commute_location_preview"
        private const val KEY_ENABLED = "enabled"
        private const val KEY_STATUS = "status"
        private const val DEFAULT_LAT = 51.5074
        private const val DEFAULT_LNG = -0.1278

        fun setEnabled(context: Context, enabled: Boolean) {
            val app = context.applicationContext
            val prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            if (enabled) {
                prefs.edit().putBoolean(KEY_ENABLED, true).putString(KEY_STATUS, "Starting").apply()
                try {
                    val intent = Intent(app, MockLocationService::class.java).setAction("com.commute.app.MOCK_LOCATION_START")
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) app.startForegroundService(intent)
                    else app.startService(intent)
                } catch (error: Exception) {
                    prefs.edit().putBoolean(KEY_ENABLED, false)
                        .putString(KEY_STATUS, "Could not start: " + (error.message ?: "service unavailable")).apply()
                    CommuteLogger.error("MockGPS", "Unable to start mock location service: " + error.message)
                }
            } else {
                prefs.edit().putBoolean(KEY_ENABLED, false).putString(KEY_STATUS, "Off").apply()
                app.stopService(Intent(app, MockLocationService::class.java))
            }
        }
    }

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var locationJob: Job? = null
    private lateinit var locationManager: LocationManager
    private val activeProviders = linkedSetOf<String>()

    override fun onCreate() {
        super.onCreate()
        locationManager = getSystemService(Context.LOCATION_SERVICE) as LocationManager
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val enabled = getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, false)
        if (intent?.action == "com.commute.app.MOCK_LOCATION_STOP" || !enabled) {
            stopMocking()
            stopSelf()
            return START_NOT_STICKY
        }

        startAsForegroundService()
        if (locationJob?.isActive != true) {
            locationJob = serviceScope.launch { injectSavedLocationLoop() }
        }
        return START_STICKY
    }

    private fun startAsForegroundService() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Park Anywhere", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Shows when system-wide mock location is enabled"
                setShowBadge(false)
            }
        )
        val notification = Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .setContentTitle("Park Anywhere is active")
            .setContentText("Phone location is set to your saved pin")
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }

    private suspend fun injectSavedLocationLoop() {
        try {
            installProvider(LocationManager.GPS_PROVIDER, satellite = true)
            try {
                installProvider(LocationManager.NETWORK_PROVIDER, satellite = false)
            } catch (error: Exception) {
                CommuteLogger.warn("MockGPS", "Network test provider unavailable: " + error.message)
            }

            updateStatus(true, "Active")
            CommuteLogger.info("MockGPS", "System-wide mock location provider started")

            while (serviceScope.isActive) {
                val preferences = applicationContext.dataStore.data.first()
                val latitude = (preferences[SettingsKeys.LAST_LAT] ?: 51.5074f).toDouble()
                val longitude = (preferences[SettingsKeys.LAST_LNG] ?: (-0.1278f)).toDouble()
                if (latitude !in -90.0..90.0 || longitude !in -180.0..180.0) {
                    throw IllegalStateException("Saved pin is outside valid coordinate ranges")
                }
                publishLocation(LocationManager.GPS_PROVIDER, latitude, longitude, 5f)
                if (LocationManager.NETWORK_PROVIDER in activeProviders) {
                    try {
                        publishLocation(LocationManager.NETWORK_PROVIDER, latitude, longitude, 15f)
                    } catch (error: Exception) {
                        CommuteLogger.warn("MockGPS", "Network location update skipped: " + error.message)
                    }
                }
                delay(1000L)
            }
        } catch (error: CancellationException) {
            throw error
        } catch (error: SecurityException) {
            val message = "Select Commute in Developer options > Mock location app"
            CommuteLogger.error("MockGPS", message + ": " + error.message)
            stopMocking()
            updateStatus(false, message)
            stopSelf()
        } catch (error: Exception) {
            val message = "Mock GPS stopped: " + (error.message ?: "provider error")
            CommuteLogger.error("MockGPS", message)
            stopMocking()
            updateStatus(false, message)
            stopSelf()
        }
    }

    @Suppress("DEPRECATION")
    private fun installProvider(provider: String, satellite: Boolean) {
        locationManager.addTestProvider(
            provider,
            !satellite,
            satellite,
            !satellite,
            false,
            satellite,
            satellite,
            satellite,
            if (satellite) Criteria.POWER_HIGH else Criteria.POWER_LOW,
            if (satellite) Criteria.ACCURACY_FINE else Criteria.ACCURACY_COARSE,
        )
        locationManager.setTestProviderEnabled(provider, true)
        activeProviders.add(provider)
    }

    @Suppress("DEPRECATION")
    private fun publishLocation(provider: String, latitude: Double, longitude: Double, accuracy: Float) {
        val location = Location(provider).apply {
            this.latitude = latitude
            this.longitude = longitude
            this.accuracy = accuracy
            time = System.currentTimeMillis()
            elapsedRealtimeNanos = SystemClock.elapsedRealtimeNanos()
        }
        locationManager.setTestProviderLocation(provider, location)
    }

    @Suppress("DEPRECATION")
    private fun stopMocking() {
        locationJob?.cancel()
        locationJob = null
        activeProviders.toList().forEach { provider ->
            try { locationManager.setTestProviderEnabled(provider, false) } catch (_: Exception) {}
            try { locationManager.removeTestProvider(provider) } catch (_: Exception) {}
        }
        activeProviders.clear()
        getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putBoolean(KEY_ENABLED, false).putString(KEY_STATUS, "Off").apply()
    }

    private fun updateStatus(enabled: Boolean, status: String) {
        getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putBoolean(KEY_ENABLED, enabled).putString(KEY_STATUS, status).apply()
    }

    override fun onDestroy() {
        val statusBeforeCleanup = getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_STATUS, "Off") ?: "Off"
        stopMocking()
        if (statusBeforeCleanup != "Off") updateStatus(false, statusBeforeCleanup)
        serviceScope.cancel()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
'''

service_path.write_text(service_content)

# Register the service as an explicitly user-started special-use foreground service.
manifest = manifest_path.read_text()
for permission in (
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_COARSE_LOCATION",
    "android.permission.ACCESS_MOCK_LOCATION",
):
    if 'android:name="' + permission + '"' not in manifest:
        manifest = manifest.replace(
            "<application",
            '    <uses-permission android:name="' + permission + '" />\n    <application',
            1,
        )

service_name = 'android:name="com.commute.app.service.MockLocationService"'
if service_name not in manifest:
    app_end = manifest.rfind("</application>")
    if app_end < 0:
        raise SystemExit("Manifest application closing tag not found")
    declaration = '''
        <service
            android:name="com.commute.app.service.MockLocationService"
            android:enabled="true"
            android:exported="false"
            android:foregroundServiceType="specialUse">
            <property
                android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
                android:value="User-started system-wide mock GPS provider using the saved pin until disabled" />
        </service>
'''
    manifest = manifest[:app_end] + declaration + manifest[app_end:]
manifest_path.write_text(manifest)

# Connect the GPS screen switch to the persistent Android mock provider.
gps = gps_path.read_text()
if "import com.commute.app.service.MockLocationService" not in gps:
    gps = gps.replace(
        "import com.commute.app.viewmodel.CommuteViewModel\n",
        "import com.commute.app.viewmodel.CommuteViewModel\nimport com.commute.app.service.MockLocationService\n",
        1,
    )
gps = gps.replace(
    'label  = if (previewEnabled) "PREVIEW ON" else "PREVIEW OFF"',
    'label  = if (previewEnabled) "MOCK GPS ON" else "MOCK GPS OFF"',
    1,
)
gps = gps.replace(
    'Text("Park Anywhere preview", color = TextPrimary, style = MaterialTheme.typography.titleSmall)',
    'Text("System-wide phone location", color = TextPrimary, style = MaterialTheme.typography.titleSmall)',
    1,
)
gps = gps.replace(
    '"Uses your saved pin inside Commute only; Voi and device GPS stay unchanged."',
    '"Changes the handset location seen by apps that use phone GPS. Select Commute as the mock-location app in Developer options. The scooter has its own GPS."',
    1,
)
gps = gps.replace(
    'previewPreferences.edit().putBoolean("enabled", enabled).apply()\n                    previewEnabled = enabled',
    'MockLocationService.setEnabled(context, enabled)\n                    previewEnabled = enabled',
    1,
)
gps = gps.replace(
    '"Your last selected pin is saved automatically. Preview mode changes this screen only."',
    '"Your last selected pin is saved automatically and is used by the system-wide mock GPS provider while enabled."',
    1,
)
gps_path.write_text(gps)

# Keep the Mods tile in sync with the same service and preference state.
mods = mods_path.read_text()
if "import com.commute.app.service.MockLocationService" not in mods:
    mods = mods.replace(
        "import com.commute.app.viewmodel.CommuteViewModel\n",
        "import com.commute.app.viewmodel.CommuteViewModel\nimport com.commute.app.service.MockLocationService\n",
        1,
    )
mods = mods.replace(
    'onToggle    = { enabled -> previewPreferences.edit().putBoolean("enabled", enabled).apply(); previewEnabled = enabled },',
    'onToggle    = { enabled -> MockLocationService.setEnabled(context, enabled); previewEnabled = enabled },',
    1,
)
mods_path.write_text(mods)

# Make the floating overlay control start/stop the same service, not just flip a UI flag.
overlay = overlay_path.read_text()
overlay = overlay.replace("PARK ANYWHERE PREVIEW  ·  ON", "PARK ANYWHERE  ·  ON")
overlay = overlay.replace("PARK ANYWHERE PREVIEW  ·  OFF", "PARK ANYWHERE  ·  OFF")
overlay = overlay.replace(
    'preferences.edit().putBoolean(LOCATION_PREVIEW_ENABLED, next).apply()\n            CommuteLogger.info("LocationPreview", "Commute-only location preview " + if (next) "enabled" else "disabled")',
    'MockLocationService.setEnabled(this@OverlayService, next)\n            CommuteLogger.info("MockGPS", "System-wide mock location " + if (next) "enabled" else "disabled")',
    1,
)
helper_start = overlay.find("    private fun addLocationPreviewToggle")
helper_end = overlay.find("    private fun attachDrag", helper_start)
if helper_start < 0 or helper_end < 0:
    raise SystemExit("Overlay Park Anywhere toggle block not found")
helper = overlay[helper_start:helper_end]
helper = helper.replace(
    "            renderExpanded()\\n        }\\n",
    "            renderExpanded()\\n            handler.postDelayed({ if (panel != null) renderExpanded() }, 1800L)\\n        }\\n",
    1,
)
overlay = overlay[:helper_start] + helper + overlay[helper_end:]
overlay_path.write_text(overlay)

# Build-time checks: the injection must live in the service and all three controls
# must call it. This prevents another preview-only APK being published.
assert "setTestProviderLocation" in service_path.read_text()
assert "SettingsKeys.LAST_LAT" in service_path.read_text()
assert "SettingsKeys.LAST_LNG" in service_path.read_text()
assert "MockLocationService.setEnabled" in gps_path.read_text()
assert "MockLocationService.setEnabled" in mods_path.read_text()
assert "MockLocationService.setEnabled" in overlay_path.read_text()
assert service_name in manifest_path.read_text()
print("Applied system-wide mock GPS service, saved-pin injection, and shared controls.")
