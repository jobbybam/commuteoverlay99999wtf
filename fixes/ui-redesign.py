from pathlib import Path

root = Path("_project/app/src/main/java/com/commute/app")
screens = root / "ui/screens"

def edit(path, replacements):
    text = path.read_text()
    for old, new, label in replacements:
        if old not in text:
            raise SystemExit(f"Expected source block not found in {path}: {label}")
        text = text.replace(old, new, 1)
    path.write_text(text)

home = screens / "HomeScreen.kt"
edit(home, [
    ('    object Profile : Screen("profile")\n', '', "remove profile route"),
    ('''            composable(Screen.Profile.route) {
                ProfileScreen(
                    viewModel = viewModel,
                    onModSettings = { navController.navigate(Screen.ModSettings.route) },
                )
            }
''', '', "remove profile destination"),
    ('''        NavigationBarItem(
            selected = current == Screen.Profile.route,
            onClick = { nav.navigate(Screen.Profile.route) { popUpTo(Screen.Home.route) } },
            icon = { Icon(Icons.Default.Person, null) }, label = { Text("Profile") }, colors = navBarColors(),
        )
''', '''        NavigationBarItem(
            selected = current in setOf(Screen.ModSettings.route, Screen.GpsMod.route, Screen.DebugLog.route, Screen.VehicleInfo.route),
            onClick = { nav.navigate(Screen.ModSettings.route) { popUpTo(Screen.Home.route) { inclusive = false }; launchSingleTop = true } },
            icon = { Icon(Icons.Default.Tune, null) }, label = { Text("Mods") }, colors = navBarColors(),
        )
''', "replace profile tab with mods"),
    ('''        Text(
            "A standalone companion panel. Voi stays separate and untouched.",
            style = MaterialTheme.typography.bodyMedium,
            color = TextSecond,
            textAlign = TextAlign.Center,
        )
''', '', "remove companion disclaimer"),
    ('''        Text(
            "The overlay is user-started. The charging monitor uses a notification to open the dashboard because Android may block automatic screen launches in the background.",
            style = MaterialTheme.typography.bodySmall, color = IconGrey, textAlign = TextAlign.Center,
        )
''', '', "remove launch disclaimer"),
    ('''            onClick = {
                val launch = context.packageManager.getLaunchIntentForPackage("io.voiapp.voi")
                if (launch != null) context.startActivity(launch)
                else Toast.makeText(context, "Voi is not installed", Toast.LENGTH_LONG).show()
            }, modifier = Modifier.fillMaxWidth(),
''', '''            onClick = { openVoiApp(context) }, modifier = Modifier.fillMaxWidth(),
''', "use robust voi package detection"),
    ('import androidx.compose.ui.text.style.TextAlign\n', '', "remove unused text align import"),
    ('The dashboard will show GPS unavailable.', 'The dashboard will show your location as unavailable.', "rename gps wording"),
])

# Use package metadata to distinguish an installed app from a missing launch intent.
home_text = home.read_text()
anchor = 'private fun enableChargingMonitor(context: Context, viewModel: CommuteViewModel) {'
helper = '''@Suppress("DEPRECATION")
private fun openVoiApp(context: Context) {
    val packageName = "io.voiapp.voi"
    val packageManager = context.packageManager
    val installed = try {
        packageManager.getPackageInfo(packageName, 0)
        true
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    if (!installed) {
        Toast.makeText(context, "Voi is not installed", Toast.LENGTH_LONG).show()
        return
    }

    val launchIntent = packageManager.getLaunchIntentForPackage(packageName)
        ?: Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage(packageName)
    try {
        context.startActivity(launchIntent)
    } catch (_: Exception) {
        Toast.makeText(context, "Voi could not be opened", Toast.LENGTH_LONG).show()
    }
}

'''
if anchor not in home_text:
    raise SystemExit("Could not find HomeScreen helper insertion point")
home.write_text(home_text.replace(anchor, helper + anchor, 1))

mods = screens / "ModSettingsScreen.kt"
edit(mods, [
    ('CommuteTopBar(title = "COMMUTE MOD SETTINGS", onBack = onBack)', 'CommuteTopBar(title = "MODS", onBack = onBack)', "rename mods header"),
    ('''        Spacer(Modifier.height(16.dp))

        Text(
            text     = "Experimental features for authorised testing.",
            style    = MaterialTheme.typography.bodySmall,
            color    = IconGrey,
            modifier = Modifier.padding(horizontal = 16.dp),
        )

        Spacer(Modifier.height(16.dp))
''', '''        Spacer(Modifier.height(16.dp))
''', "remove experimental disclaimer"),
    ('title       = "GPS",', 'title       = "Park Anywhere",', "rename gps tile"),
    ('subtitle    = "Mock location testing",', 'subtitle    = "Choose a location",', "simplify park anywhere subtitle"),
    ('''        } else {
            Text(
                "Unavailable",
                style = MaterialTheme.typography.labelSmall,
                color = IconGrey,
            )
        }
''', '''        }
''', "remove duplicate unavailable label"),
])

gps = screens / "GpsModScreen.kt"
edit(gps, [
    ('title   = "GPS",', 'title   = "Park Anywhere",', "rename park anywhere screen"),
    ('In Developer Options, choose Commute under Select mock location app. Android requires you to do this manually. Mock updates run only while this GPS screen is open.',
     'Select Commute as the mock location app in Developer Options. Location changes apply while this screen is open.',
     "shorten setup instruction"),
])

vehicle = screens / "VehicleInfoScreen.kt"
vehicle.write_text('''package com.commute.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ElectricScooter
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.commute.app.ui.components.CommuteCard
import com.commute.app.ui.components.CommuteTopBar
import com.commute.app.ui.components.SectionDivider
import com.commute.app.ui.theme.*

@Composable
fun VehicleInfoScreen(onBack: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Black),
    ) {
        CommuteTopBar(title = "VEHICLE", onBack = onBack)
        Spacer(Modifier.height(16.dp))

        CommuteCard(modifier = Modifier.padding(horizontal = 16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    Icons.Default.ElectricScooter,
                    contentDescription = null,
                    tint = IconGrey,
                    modifier = Modifier.size(32.dp),
                )
                Spacer(Modifier.width(12.dp))
                Column {
                    Text("Vehicle", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                    Text("Unavailable", style = MaterialTheme.typography.bodySmall, color = IconGrey)
                }
            }
            SectionDivider()
            Row(
                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("Battery", style = MaterialTheme.typography.bodyMedium, color = TextSecond, modifier = Modifier.weight(1f))
                Text("Unavailable", style = MaterialTheme.typography.bodyMedium, color = IconGrey)
            }
        }
    }
}
''')

# The old profile page exposed the phone battery as a generic battery field and included a Voi sign-in prompt.
profile = screens / "ProfileScreen.kt"
if profile.exists():
    profile.unlink()

print("Commute UI transformations applied")
