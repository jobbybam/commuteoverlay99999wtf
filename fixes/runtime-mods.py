from pathlib import Path

root = Path("_project/app/src/main/java/com/commute/app")
service_dir = root / "service"
screens = root / "ui/screens"

# Shared navigation extra used by the floating menu.
main = root / "MainActivity.kt"
s = main.read_text()
if "const val EXTRA_START_SCREEN" not in s:
    old = "class MainActivity : ComponentActivity() {"
    if old not in s: raise SystemExit("MainActivity insertion point missing")
    s = s.replace(old, 'const val EXTRA_START_SCREEN = "com.commute.app.extra.START_SCREEN"\n\n' + old, 1)
main.write_text(s)

# Allow the floating menu to open a specific page directly.
home = screens / "HomeScreen.kt"
s = home.read_text()
if "import com.commute.app.EXTRA_START_SCREEN" not in s:
    s = s.replace(
        "import com.commute.app.service.ChargingMonitorService",
        "import com.commute.app.EXTRA_START_SCREEN\nimport com.commute.app.service.ChargingMonitorService",
        1,
    )
old = """fun MainNavigation(viewModel: CommuteViewModel) {
    val navController = rememberNavController()"""
new = """fun MainNavigation(viewModel: CommuteViewModel) {
    val context = LocalContext.current
    val requestedRoute = (context as? android.app.Activity)?.intent?.getStringExtra(EXTRA_START_SCREEN)
    val startRoute = requestedRoute?.takeIf {
        it in setOf(Screen.Home.route, Screen.ModSettings.route, Screen.GpsMod.route, Screen.DebugLog.route, Screen.VehicleInfo.route)
    } ?: Screen.Home.route
    val navController = rememberNavController()"""
if old not in s: raise SystemExit("MainNavigation start not found")
s = s.replace(old, new, 1)
s = s.replace("startDestination = Screen.Home.route,", "startDestination = startRoute,", 1)

old = "var overlayRunning by remember { mutableStateOf(OverlayService.isRunning) }"
new = """var overlayRunning by remember { mutableStateOf(OverlayService.isBubbleVisible) }
    val overlayPrefs = remember { context.getSharedPreferences("commute_overlay", Context.MODE_PRIVATE) }
    var autoShowVoi by remember { mutableStateOf(overlayPrefs.getBoolean("auto_show_voi", false)) }
    var usageAccess by remember { mutableStateOf(hasUsageStatsAccess(context)) }"""
if old not in s: raise SystemExit("Overlay state declaration not found")
s = s.replace(old, new, 1)
s = s.replace(
    "        overlayRunning = OverlayService.isRunning\n        CommuteLogger.info",
    """        overlayRunning = OverlayService.isBubbleVisible
        usageAccess = hasUsageStatsAccess(context)
        autoShowVoi = overlayPrefs.getBoolean("auto_show_voi", false)
        CommuteLogger.info""",
    1,
)
s = s.replace(
    "                overlayRunning = OverlayService.isRunning\n            }",
    """                overlayRunning = OverlayService.isBubbleVisible
                usageAccess = hasUsageStatsAccess(context)
                autoShowVoi = overlayPrefs.getBoolean("auto_show_voi", false)
            }""",
    1,
)

start = s.find("                            if (overlayRunning) {")
end = s.find("                        }, modifier = Modifier.fillMaxWidth(),", start)
if start < 0 or end < 0: raise SystemExit("Overlay button action block not found")
manual = """                            if (overlayRunning) {
                                try {
                                    context.startService(Intent(context, OverlayService::class.java).setAction(OverlayService.ACTION_HIDE_MANUAL))
                                } catch (error: Exception) {
                                    CommuteLogger.error("Overlay", "Hide request failed: " + error.message)
                                }
                                overlayRunning = false
                            } else {
                                try {
                                    ContextCompat.startForegroundService(
                                        context,
                                        Intent(context, OverlayService::class.java).setAction(OverlayService.ACTION_MANUAL),
                                    )
                                    overlayRunning = true
                                } catch (error: Exception) {
                                    overlayRunning = false
                                    CommuteLogger.error("Overlay", "Start request failed: " + error.message)
                                }
                            }
"""
s = s[:start] + manual + s[end:]

anchor = """                    ) { Text(if (overlayRunning) "Hide floating panel" else "Show floating panel") }
                }
            }
        }

        Spacer(Modifier.height(12.dp))"""
addition = """                    ) { Text(if (overlayRunning) "Hide floating panel" else "Show floating panel") }
                }
                Spacer(Modifier.height(12.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Show automatically in Voi", color = TextPrimary)
                        Text(
                            if (usageAccess) "Only visible while Voi is open" else "Requires Android Usage Access",
                            color = TextSecond,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    Switch(
                        checked = autoShowVoi,
                        onCheckedChange = { enabled ->
                            if (!Settings.canDrawOverlays(context)) {
                                Toast.makeText(context, "Enable overlay access first", Toast.LENGTH_LONG).show()
                            } else if (enabled && !hasUsageStatsAccess(context)) {
                                usageAccess = false
                                Toast.makeText(context, "Allow Commute under Usage Access, then enable this switch again", Toast.LENGTH_LONG).show()
                                try {
                                    context.startActivity(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
                                } catch (error: Exception) {
                                    CommuteLogger.warn("Overlay", "Usage Access settings unavailable: " + error.message)
                                }
                            } else {
                                autoShowVoi = enabled
                                overlayPrefs.edit().putBoolean("auto_show_voi", enabled).apply()
                                val command = Intent(context, OverlayService::class.java).setAction(
                                    if (enabled) OverlayService.ACTION_ENABLE_AUTO else OverlayService.ACTION_DISABLE_AUTO
                                )
                                try {
                                    if (enabled) ContextCompat.startForegroundService(context, command)
                                    else if (OverlayService.isRunning) context.startService(command)
                                } catch (error: Exception) {
                                    CommuteLogger.error("Overlay", "Automatic overlay update failed: " + error.message)
                                }
                            }
                        },
                        colors = SwitchDefaults.colors(
                            checkedThumbColor = Black,
                            checkedTrackColor = TextPrimary,
                            uncheckedThumbColor = IconGrey,
                            uncheckedTrackColor = Surface2,
                        ),
                    )
                }
            }
        }

        Spacer(Modifier.height(12.dp))"""
if anchor not in s: raise SystemExit("Overlay card insertion point missing")
s = s.replace(anchor, addition, 1)

if "private fun hasUsageStatsAccess(context: Context)" not in s:
    helper = """
private fun hasUsageStatsAccess(context: Context): Boolean {
    return try {
        val appOps = context.getSystemService(Context.APP_OPS_SERVICE) as android.app.AppOpsManager
        val mode = if (Build.VERSION.SDK_INT >= 29) {
            appOps.unsafeCheckOpNoThrow(
                android.app.AppOpsManager.OPSTR_GET_USAGE_STATS,
                android.os.Process.myUid(),
                context.packageName,
            )
        } else {
            @Suppress("DEPRECATION")
            appOps.checkOpNoThrow(
                android.app.AppOpsManager.OPSTR_GET_USAGE_STATS,
                android.os.Process.myUid(),
                context.packageName,
            )
        }
        mode == android.app.AppOpsManager.MODE_ALLOWED
    } catch (_: Exception) {
        false
    }
}

"""
    marker = '@Suppress("DEPRECATION")\nprivate fun openVoiApp'
    if marker not in s: raise SystemExit("HomeScreen helper insertion point missing")
    s = s.replace(marker, helper + marker, 1)
home.write_text(s)

# Floating bubble with expandable action panel and foreground-app visibility rules.
overlay = service_dir / "OverlayService.kt"
overlay.write_text("""package com.commute.app.service

import android.app.AppOpsManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Process
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView
import com.commute.app.EXTRA_START_SCREEN
import com.commute.app.MainActivity
import com.commute.app.ui.screens.DashboardActivity
import com.commute.app.util.CommuteLogger
import kotlin.math.roundToInt

class OverlayService : Service() {
    private var windowManager: WindowManager? = null
    private var panel: LinearLayout? = null
    private var windowParams: WindowManager.LayoutParams? = null
    private var manualVisible = false
    private var autoVoiEnabled = false
    private var temporarilyHidden = false
    private val handler = Handler(Looper.getMainLooper())

    private val foregroundCheck = object : Runnable {
        override fun run() {
            updatePanelVisibility()
            if (autoVoiEnabled) handler.postDelayed(this, 900L)
        }
    }

    override fun onCreate() {
        super.onCreate()
        try {
            startAsForegroundService()
            if (!Settings.canDrawOverlays(this)) {
                CommuteLogger.warn("Overlay", "Overlay permission is not enabled")
                stopSelf()
                return
            }
            windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
            autoVoiEnabled = getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(PREF_AUTO_VOI, false)
            isRunning = true
            if (autoVoiEnabled) handler.post(foregroundCheck)
            updatePanelVisibility()
        } catch (error: Exception) {
            CommuteLogger.error("Overlay", "Unable to start overlay: " + error.message)
            stopSelf()
        }
    }

    private fun startAsForegroundService() {
        val channelId = "commute_overlay_status"
        val manager = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(channelId, "Commute floating button", NotificationManager.IMPORTANCE_LOW).apply {
                    description = "Keeps the Commute floating button available when enabled"
                    setShowBadge(false)
                }
            )
        }
        val stopIntent = Intent(this, OverlayService::class.java).setAction(ACTION_STOP)
        val stopPendingIntent = PendingIntent.getService(
            this, 1, stopIntent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = Notification.Builder(this, channelId)
            .setSmallIcon(android.R.drawable.ic_menu_compass)
            .setContentTitle("Commute overlay enabled")
            .setContentText("Floating mods button is ready")
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "Stop overlay", stopPendingIntent).build())
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                manualVisible = false
                autoVoiEnabled = false
                getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(PREF_AUTO_VOI, false).apply()
                stopSelf()
                return START_NOT_STICKY
            }
            ACTION_MANUAL -> {
                manualVisible = true
                temporarilyHidden = false
                updatePanelVisibility()
            }
            ACTION_HIDE_MANUAL -> {
                manualVisible = false
                updatePanelVisibility()
                if (!autoVoiEnabled) stopSelf()
            }
            ACTION_ENABLE_AUTO -> {
                autoVoiEnabled = true
                getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(PREF_AUTO_VOI, true).apply()
                handler.removeCallbacks(foregroundCheck)
                handler.post(foregroundCheck)
                updatePanelVisibility()
            }
            ACTION_DISABLE_AUTO -> {
                autoVoiEnabled = false
                getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(PREF_AUTO_VOI, false).apply()
                handler.removeCallbacks(foregroundCheck)
                updatePanelVisibility()
                if (!manualVisible) stopSelf()
            }
            ACTION_REFRESH -> {
                temporarilyHidden = false
                updatePanelVisibility()
            }
            else -> {
                autoVoiEnabled = getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(PREF_AUTO_VOI, false)
                if (autoVoiEnabled) {
                    handler.removeCallbacks(foregroundCheck)
                    handler.post(foregroundCheck)
                }
                updatePanelVisibility()
            }
        }
        return START_STICKY
    }

    private fun updatePanelVisibility() {
        val shouldShow = !temporarilyHidden && (manualVisible || (autoVoiEnabled && isVoiForeground()))
        if (shouldShow) showPanel() else hidePanel()
    }

    private fun hasUsageAccess(): Boolean {
        return try {
            val appOps = getSystemService(Context.APP_OPS_SERVICE) as AppOpsManager
            val mode = if (Build.VERSION.SDK_INT >= 29) {
                appOps.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), packageName)
            } else {
                @Suppress("DEPRECATION")
                appOps.checkOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), packageName)
            }
            mode == AppOpsManager.MODE_ALLOWED
        } catch (_: Exception) {
            false
        }
    }

    private fun isVoiForeground(): Boolean {
        if (!hasUsageAccess()) return false
        return try {
            val manager = getSystemService(Context.USAGE_STATS_SERVICE) as UsageStatsManager
            val now = System.currentTimeMillis()
            val events = manager.queryEvents(now - 24L * 60L * 60L * 1000L, now)
            val event = UsageEvents.Event()
            var foregroundPackage: String? = null
            while (events.hasNextEvent()) {
                events.getNextEvent(event)
                if (Build.VERSION.SDK_INT >= 29) {
                    when (event.eventType) {
                        UsageEvents.Event.ACTIVITY_RESUMED -> foregroundPackage = event.packageName
                        UsageEvents.Event.ACTIVITY_PAUSED -> if (foregroundPackage == event.packageName) foregroundPackage = null
                    }
                } else {
                    @Suppress("DEPRECATION")
                    when (event.eventType) {
                        UsageEvents.Event.MOVE_TO_FOREGROUND -> foregroundPackage = event.packageName
                        UsageEvents.Event.MOVE_TO_BACKGROUND -> if (foregroundPackage == event.packageName) foregroundPackage = null
                    }
                }
            }
            foregroundPackage == VOI_PACKAGE
        } catch (error: Exception) {
            CommuteLogger.warn("Overlay", "Voi foreground detection failed: " + error.message)
            false
        }
    }

    private fun showPanel() {
        if (panel == null) {
            val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            val params = WindowManager.LayoutParams(
                dp(56),
                dp(56),
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                    WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP or Gravity.START
                x = dp(16)
                y = dp(180)
            }
            panel = root
            windowParams = params
            renderCollapsed()
            windowManager?.addView(root, params)
            isBubbleVisible = true
        } else {
            isBubbleVisible = true
        }
    }

    private fun hidePanel() {
        panel?.let { view ->
            try { windowManager?.removeView(view) } catch (_: Exception) {}
        }
        panel = null
        windowParams = null
        isBubbleVisible = false
    }

    private fun renderCollapsed() {
        val root = panel ?: return
        root.removeAllViews()
        root.setPadding(0, 0, 0, 0)
        root.background = null
        val bubble = TextView(this).apply {
            text = "C"
            textSize = 19f
            gravity = Gravity.CENTER
            setTextColor(0xFFFFFFFF.toInt())
            contentDescription = "Open Commute mods"
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(0xEE252525.toInt())
                setStroke(dp(1), 0xFF777777.toInt())
            }
            elevation = dp(8).toFloat()
        }
        attachDrag(bubble, root) { renderExpanded() }
        root.addView(bubble, LinearLayout.LayoutParams(dp(56), dp(56)))
        resizeWindow()
    }

    private fun renderExpanded() {
        val root = panel ?: return
        root.removeAllViews()
        root.orientation = LinearLayout.VERTICAL
        root.setPadding(dp(10), dp(10), dp(10), dp(10))
        root.background = GradientDrawable().apply {
            setColor(0xF2181818.toInt())
            cornerRadius = dp(18).toFloat()
            setStroke(dp(1), 0xFF555555.toInt())
        }
        root.elevation = dp(12).toFloat()

        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val heading = TextView(this).apply {
            text = "COMMUTE MODS"
            textSize = 12f
            letterSpacing = 0.06f
            setTextColor(0xFFFFFFFF.toInt())
            setPadding(dp(4), dp(6), dp(4), dp(6))
        }
        attachDrag(heading, root, null)
        header.addView(heading, LinearLayout.LayoutParams(0, dp(38), 1f))
        val collapse = TextView(this).apply {
            text = "–"
            textSize = 22f
            gravity = Gravity.CENTER
            setTextColor(0xFFFFFFFF.toInt())
            setOnClickListener { renderCollapsed() }
        }
        header.addView(collapse, LinearLayout.LayoutParams(dp(32), dp(38)))
        val close = TextView(this).apply {
            text = "×"
            textSize = 22f
            gravity = Gravity.CENTER
            setTextColor(0xFFFFFFFF.toInt())
            setOnClickListener {
                manualVisible = false
                updatePanelVisibility()
                if (!autoVoiEnabled) stopSelf()
            }
        }
        header.addView(close, LinearLayout.LayoutParams(dp(32), dp(38)))
        root.addView(header)

        addAction(root, "OPEN DASHBOARD") { openDashboard() }
        addAction(root, "PARK ANYWHERE") { openCommuteScreen("gps_mod") }
        addAction(root, "ALL MODS") { openCommuteScreen("mod_settings") }
        addAction(root, "DEBUG LOG") { openCommuteScreen("debug_log") }
        addAction(root, "VEHICLE INFO") { openCommuteScreen("vehicle_info") }
        resizeWindow()
    }

    private fun addAction(root: LinearLayout, label: String, action: () -> Unit) {
        val button = TextView(this).apply {
            text = label
            textSize = 12f
            gravity = Gravity.CENTER_VERTICAL
            setTextColor(0xFFFFFFFF.toInt())
            setPadding(dp(12), 0, dp(8), 0)
            background = GradientDrawable().apply {
                setColor(0xFF303030.toInt())
                cornerRadius = dp(10).toFloat()
            }
            setOnClickListener { action() }
        }
        root.addView(button, LinearLayout.LayoutParams(dp(220), dp(42)).apply { topMargin = dp(5) })
    }

    private fun attachDrag(view: View, root: View, onTap: (() -> Unit)?) {
        var downX = 0f
        var downY = 0f
        var startX = 0
        var startY = 0
        var dragged = false
        view.setOnTouchListener { _, event ->
            val params = windowParams ?: return@setOnTouchListener false
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX
                    downY = event.rawY
                    startX = params.x
                    startY = params.y
                    dragged = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = event.rawX - downX
                    val dy = event.rawY - downY
                    if (kotlin.math.abs(dx) > dp(7) || kotlin.math.abs(dy) > dp(7)) dragged = true
                    if (dragged) {
                        params.x = startX + dx.roundToInt()
                        params.y = startY + dy.roundToInt()
                        try { windowManager?.updateViewLayout(root, params) } catch (_: Exception) {}
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!dragged) onTap?.invoke()
                    true
                }
                MotionEvent.ACTION_CANCEL -> true
                else -> true
            }
        }
    }

    private fun resizeWindow() {
        val root = panel ?: return
        val params = windowParams ?: return
        params.width = WindowManager.LayoutParams.WRAP_CONTENT
        params.height = WindowManager.LayoutParams.WRAP_CONTENT
        if (root.isAttachedToWindow) {
            try { windowManager?.updateViewLayout(root, params) } catch (_: Exception) {}
        }
    }

    private fun openDashboard() {
        temporarilyHidden = true
        hidePanel()
        try {
            startActivity(Intent(this, DashboardActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (error: Exception) {
            temporarilyHidden = false
            CommuteLogger.error("Overlay", "Dashboard launch failed: " + error.message)
            updatePanelVisibility()
        }
    }

    private fun openCommuteScreen(route: String) {
        manualVisible = false
        hidePanel()
        try {
            val intent = Intent(this, MainActivity::class.java)
                .putExtra(EXTRA_START_SCREEN, route)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            startActivity(intent)
            if (!autoVoiEnabled) stopSelf()
        } catch (error: Exception) {
            CommuteLogger.error("Overlay", "Commute screen launch failed: " + error.message)
            updatePanelVisibility()
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).roundToInt()

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        hidePanel()
        isRunning = false
        isBubbleVisible = false
        try { stopForeground(STOP_FOREGROUND_REMOVE) } catch (_: Exception) {}
        CommuteLogger.info("Overlay", "Floating mods button dismissed")
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val ACTION_MANUAL = "com.commute.app.action.OVERLAY_MANUAL"
        const val ACTION_HIDE_MANUAL = "com.commute.app.action.OVERLAY_HIDE_MANUAL"
        const val ACTION_ENABLE_AUTO = "com.commute.app.action.OVERLAY_AUTO_ON"
        const val ACTION_DISABLE_AUTO = "com.commute.app.action.OVERLAY_AUTO_OFF"
        const val ACTION_REFRESH = "com.commute.app.action.OVERLAY_REFRESH"
        private const val ACTION_STOP = "com.commute.app.action.STOP_OVERLAY"
        private const val NOTIFICATION_ID = 1101
        private const val PREFS = "commute_overlay"
        private const val PREF_AUTO_VOI = "auto_show_voi"
        private const val VOI_PACKAGE = "io.voiapp.voi"

        @Volatile var isRunning: Boolean = false
            private set
        @Volatile var isBubbleVisible: Boolean = false
            private set
    }
}
""")

# Manual dashboard launch should persist after unplug; the auto charging session still closes.
dashboard = screens / "DashboardActivity.kt"
s = dashboard.read_text()
s = s.replace(
    "class DashboardActivity : ComponentActivity() {",
    "class DashboardActivity : ComponentActivity() {\n\n    private var closeOnUnplug = false",
    1,
)
s = s.replace(
    """            if (!charging || plugged != BatteryManager.BATTERY_PLUGGED_WIRELESS) {
                CommuteLogger.info("Dashboard", "Wireless charging ended; closing dashboard")
                finish()
            }""",
    """            if (closeOnUnplug && (!charging || plugged != BatteryManager.BATTERY_PLUGGED_WIRELESS)) {
                CommuteLogger.info("Dashboard", "Wireless charging ended; closing auto-opened dashboard")
                finish()
            }""",
    1,
)
s = s.replace(
    '        CommuteLogger.info("Dashboard", "Wireless charging dashboard opened")',
    '        closeOnUnplug = intent?.getBooleanExtra(EXTRA_CLOSE_ON_UNPLUG, false) == true\n        CommuteLogger.info("Dashboard", "Dashboard opened; close-on-unplug=" + closeOnUnplug)',
    1,
)
s = s.replace(
    """    @SuppressLint("MissingPermission")
    private fun startLocationUpdates() {""",
    """    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        closeOnUnplug = intent.getBooleanExtra(EXTRA_CLOSE_ON_UNPLUG, false)
    }

    @SuppressLint("MissingPermission")
    private fun startLocationUpdates() {""",
    1,
)
s = s.replace(
    """        super.onDestroy()
        try { unregisterReceiver(chargingReceiver) } catch (_: Exception) {}""",
    """        super.onDestroy()
        if (com.commute.app.service.OverlayService.isRunning) {
            try {
                startService(
                    Intent(this, com.commute.app.service.OverlayService::class.java)
                        .setAction(com.commute.app.service.OverlayService.ACTION_REFRESH)
                )
            } catch (_: Exception) {}
        }
        try { unregisterReceiver(chargingReceiver) } catch (_: Exception) {}""",
    1,
)
class_end = """    }
}

// ── Dashboard UI"""
if class_end not in s: raise SystemExit("DashboardActivity class end marker missing")
s = s.replace(
    class_end,
    """    }

    companion object {
        const val EXTRA_CLOSE_ON_UNPLUG = "com.commute.app.extra.CLOSE_ON_UNPLUG"
    }
}

// ── Dashboard UI""",
    1,
)
dashboard.write_text(s)

charging = service_dir / "ChargingMonitorService.kt"
s = charging.read_text()
old = "val openIntent = Intent(this, DashboardActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)"
new = """val openIntent = Intent(this, DashboardActivity::class.java)
            .putExtra(DashboardActivity.EXTRA_CLOSE_ON_UNPLUG, true)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)"""
if old not in s: raise SystemExit("Charging dashboard PendingIntent block missing")
charging.write_text(s.replace(old, new, 1))

# Usage access is user-granted in Android Settings.
manifest = root.parents[3] / "AndroidManifest.xml"
s = manifest.read_text()
permission = '<uses-permission android:name="android.permission.PACKAGE_USAGE_STATS" />'
if permission not in s:
    manifest_start = s.find("<manifest")
    end = s.find(">", manifest_start)
    if manifest_start < 0 or end < 0: raise SystemExit("Manifest opening tag not found")
    s = s[:end + 1] + "\n    " + permission + s[end + 1:]
manifest.write_text(s)

print("Applied floating mods menu, Voi app visibility detection, and manual dashboard launch fix.")
