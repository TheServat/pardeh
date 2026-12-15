# R8 keep rules for release. Flutter's Gradle plugin and each plugin ship their own consumer rules; these cover the rest.

# Flutter embedding (reflection-free by design, kept explicit for safety).
-keep class io.flutter.embedding.** { *; }
-dontwarn io.flutter.embedding.**

# Deferred components (Play Core) are referenced by the engine but not used by this app.
-dontwarn com.google.android.play.core.**

# Keep line numbers so release stack traces can be symbolised with the mapping file.
-keepattributes SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile
