package ir.oly.oly_mobile

import android.app.UiModeManager
import android.content.res.Configuration
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // Lets the UI switch to the 10-foot layout on Android TV.
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "oly/device").setMethodCallHandler { call, result ->
            if (call.method == "isTv") {
                val ui = getSystemService(UI_MODE_SERVICE) as UiModeManager
                result.success(ui.currentModeType == Configuration.UI_MODE_TYPE_TELEVISION)
            } else {
                result.notImplemented()
            }
        }
    }
}
