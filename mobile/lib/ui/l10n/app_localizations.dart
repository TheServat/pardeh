import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:material_ui/material_ui.dart' show GlobalMaterialLocalizations;
import 'package:intl/intl.dart' as intl;

import 'app_localizations_en.dart';
import 'app_localizations_fa.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of L10n
/// returned by `L10n.of(context)`.
///
/// Applications need to include `L10n.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'l10n/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: L10n.localizationsDelegates,
///   supportedLocales: L10n.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the L10n.supportedLocales
/// property.
abstract class L10n {
  L10n(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static L10n of(BuildContext context) {
    return Localizations.of<L10n>(context, L10n)!;
  }

  static const LocalizationsDelegate<L10n> delegate = _L10nDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegates.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        ...GlobalMaterialLocalizations.delegates,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('en'),
    Locale('fa'),
  ];

  /// No description provided for @appName.
  ///
  /// In en, this message translates to:
  /// **'Pisheyar'**
  String get appName;

  /// No description provided for @signInTitle.
  ///
  /// In en, this message translates to:
  /// **'Your videos, your subtitles'**
  String get signInTitle;

  /// No description provided for @signInSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Sign in with your Pisheyar account to see the videos you subtitled on the desktop app.'**
  String get signInSubtitle;

  /// No description provided for @signInButton.
  ///
  /// In en, this message translates to:
  /// **'Sign in with Pisheyar'**
  String get signInButton;

  /// No description provided for @signInGoogleHint.
  ///
  /// In en, this message translates to:
  /// **'You can also sign in with Google, Telegram or Bale.'**
  String get signInGoogleHint;

  /// No description provided for @signInWaitingTitle.
  ///
  /// In en, this message translates to:
  /// **'Approve this device'**
  String get signInWaitingTitle;

  /// No description provided for @signInInstructions.
  ///
  /// In en, this message translates to:
  /// **'A browser page opened. Sign in there (email, Google, Telegram or Bale) and approve the code below. If it did not open, tap the button and enter the code.'**
  String get signInInstructions;

  /// No description provided for @signInCodeLabel.
  ///
  /// In en, this message translates to:
  /// **'Your code'**
  String get signInCodeLabel;

  /// No description provided for @signInOpenBrowser.
  ///
  /// In en, this message translates to:
  /// **'Open the sign-in page'**
  String get signInOpenBrowser;

  /// No description provided for @signInCancel.
  ///
  /// In en, this message translates to:
  /// **'Cancel'**
  String get signInCancel;

  /// No description provided for @signInDenied.
  ///
  /// In en, this message translates to:
  /// **'The request was denied in the browser.'**
  String get signInDenied;

  /// No description provided for @signInExpired.
  ///
  /// In en, this message translates to:
  /// **'The code expired. Start again.'**
  String get signInExpired;

  /// No description provided for @signInFailed.
  ///
  /// In en, this message translates to:
  /// **'Sign-in could not be completed. Check your connection and try again.'**
  String get signInFailed;

  /// No description provided for @myVideos.
  ///
  /// In en, this message translates to:
  /// **'My videos'**
  String get myVideos;

  /// No description provided for @emptyTitle.
  ///
  /// In en, this message translates to:
  /// **'No videos yet'**
  String get emptyTitle;

  /// No description provided for @emptyBody.
  ///
  /// In en, this message translates to:
  /// **'Generate subtitles for a YouTube video in the Pisheyar desktop app and sign in there with the same account. It will show up here.'**
  String get emptyBody;

  /// No description provided for @offlineBanner.
  ///
  /// In en, this message translates to:
  /// **'You are offline. Showing saved videos.'**
  String get offlineBanner;

  /// No description provided for @offlineEmpty.
  ///
  /// In en, this message translates to:
  /// **'You are offline and nothing is saved yet. Connect once to load your videos.'**
  String get offlineEmpty;

  /// No description provided for @errorTitle.
  ///
  /// In en, this message translates to:
  /// **'Something went wrong'**
  String get errorTitle;

  /// No description provided for @retry.
  ///
  /// In en, this message translates to:
  /// **'Try again'**
  String get retry;

  /// No description provided for @percentValue.
  ///
  /// In en, this message translates to:
  /// **'{n}%'**
  String percentValue(int n);

  /// No description provided for @progressPercent.
  ///
  /// In en, this message translates to:
  /// **'{percent}% watched'**
  String progressPercent(int percent);

  /// No description provided for @durationHm.
  ///
  /// In en, this message translates to:
  /// **'{hours}h {minutes}m'**
  String durationHm(int hours, int minutes);

  /// No description provided for @durationMin.
  ///
  /// In en, this message translates to:
  /// **'{minutes} min'**
  String durationMin(int minutes);

  /// No description provided for @videoSemantics.
  ///
  /// In en, this message translates to:
  /// **'{title}, {duration}, {progress}'**
  String videoSemantics(Object title, Object duration, Object progress);

  /// No description provided for @subtitlesDual.
  ///
  /// In en, this message translates to:
  /// **'English and Persian'**
  String get subtitlesDual;

  /// No description provided for @subtitlesEn.
  ///
  /// In en, this message translates to:
  /// **'English'**
  String get subtitlesEn;

  /// No description provided for @subtitlesFa.
  ///
  /// In en, this message translates to:
  /// **'Persian'**
  String get subtitlesFa;

  /// No description provided for @subtitlesOff.
  ///
  /// In en, this message translates to:
  /// **'Off'**
  String get subtitlesOff;

  /// No description provided for @subtitleSettings.
  ///
  /// In en, this message translates to:
  /// **'Subtitle settings'**
  String get subtitleSettings;

  /// No description provided for @subtitleMode.
  ///
  /// In en, this message translates to:
  /// **'Subtitles'**
  String get subtitleMode;

  /// No description provided for @textSize.
  ///
  /// In en, this message translates to:
  /// **'Text size'**
  String get textSize;

  /// No description provided for @subtitlePosition.
  ///
  /// In en, this message translates to:
  /// **'Position'**
  String get subtitlePosition;

  /// No description provided for @positionLow.
  ///
  /// In en, this message translates to:
  /// **'Low'**
  String get positionLow;

  /// No description provided for @positionHigh.
  ///
  /// In en, this message translates to:
  /// **'High'**
  String get positionHigh;

  /// No description provided for @fullscreen.
  ///
  /// In en, this message translates to:
  /// **'Full screen'**
  String get fullscreen;

  /// No description provided for @exitFullscreen.
  ///
  /// In en, this message translates to:
  /// **'Exit full screen'**
  String get exitFullscreen;

  /// No description provided for @communitySubtitles.
  ///
  /// In en, this message translates to:
  /// **'Community subtitles'**
  String get communitySubtitles;

  /// No description provided for @communityBody.
  ///
  /// In en, this message translates to:
  /// **'Subtitles shared by other people for this video.'**
  String get communityBody;

  /// No description provided for @communityEmpty.
  ///
  /// In en, this message translates to:
  /// **'No community subtitles for this video.'**
  String get communityEmpty;

  /// No description provided for @communityUse.
  ///
  /// In en, this message translates to:
  /// **'Use these subtitles'**
  String get communityUse;

  /// No description provided for @ownSubtitles.
  ///
  /// In en, this message translates to:
  /// **'My subtitles'**
  String get ownSubtitles;

  /// No description provided for @noSubtitles.
  ///
  /// In en, this message translates to:
  /// **'No subtitles for this video yet.'**
  String get noSubtitles;

  /// No description provided for @subtitlesLoading.
  ///
  /// In en, this message translates to:
  /// **'Loading subtitles'**
  String get subtitlesLoading;

  /// No description provided for @subtitlesFailed.
  ///
  /// In en, this message translates to:
  /// **'Subtitles could not be loaded.'**
  String get subtitlesFailed;

  /// No description provided for @subtitlesFromCommunity.
  ///
  /// In en, this message translates to:
  /// **'Community subtitles'**
  String get subtitlesFromCommunity;

  /// No description provided for @wordCardTitle.
  ///
  /// In en, this message translates to:
  /// **'Word'**
  String get wordCardTitle;

  /// No description provided for @wordCardTranslation.
  ///
  /// In en, this message translates to:
  /// **'Line translation'**
  String get wordCardTranslation;

  /// No description provided for @wordCardNone.
  ///
  /// In en, this message translates to:
  /// **'No translation available for this line.'**
  String get wordCardNone;

  /// No description provided for @close.
  ///
  /// In en, this message translates to:
  /// **'Close'**
  String get close;

  /// No description provided for @playerUnavailable.
  ///
  /// In en, this message translates to:
  /// **'This video cannot be played in the app.'**
  String get playerUnavailable;

  /// No description provided for @openInYouTube.
  ///
  /// In en, this message translates to:
  /// **'Open on YouTube'**
  String get openInYouTube;

  /// No description provided for @back.
  ///
  /// In en, this message translates to:
  /// **'Back'**
  String get back;

  /// No description provided for @settings.
  ///
  /// In en, this message translates to:
  /// **'Settings'**
  String get settings;

  /// No description provided for @language.
  ///
  /// In en, this message translates to:
  /// **'Language'**
  String get language;

  /// No description provided for @persian.
  ///
  /// In en, this message translates to:
  /// **'Persian'**
  String get persian;

  /// No description provided for @english.
  ///
  /// In en, this message translates to:
  /// **'English'**
  String get english;

  /// No description provided for @theme.
  ///
  /// In en, this message translates to:
  /// **'Theme'**
  String get theme;

  /// No description provided for @themeSystem.
  ///
  /// In en, this message translates to:
  /// **'System'**
  String get themeSystem;

  /// No description provided for @themeLight.
  ///
  /// In en, this message translates to:
  /// **'Light'**
  String get themeLight;

  /// No description provided for @themeDark.
  ///
  /// In en, this message translates to:
  /// **'Dark'**
  String get themeDark;

  /// No description provided for @signOut.
  ///
  /// In en, this message translates to:
  /// **'Sign out'**
  String get signOut;

  /// No description provided for @signOutConfirm.
  ///
  /// In en, this message translates to:
  /// **'Sign out of this device? Saved videos stay on the phone.'**
  String get signOutConfirm;

  /// No description provided for @cancel.
  ///
  /// In en, this message translates to:
  /// **'Cancel'**
  String get cancel;

  /// No description provided for @about.
  ///
  /// In en, this message translates to:
  /// **'About'**
  String get about;

  /// No description provided for @versionLabel.
  ///
  /// In en, this message translates to:
  /// **'Version {version}'**
  String versionLabel(Object version);

  /// No description provided for @signedInAs.
  ///
  /// In en, this message translates to:
  /// **'Signed in as {name}'**
  String signedInAs(Object name);

  /// No description provided for @errNetwork.
  ///
  /// In en, this message translates to:
  /// **'No connection to the Pisheyar server.'**
  String get errNetwork;

  /// No description provided for @errTimeout.
  ///
  /// In en, this message translates to:
  /// **'The server took too long to answer.'**
  String get errTimeout;

  /// No description provided for @errServer.
  ///
  /// In en, this message translates to:
  /// **'The server had a problem. Try again later.'**
  String get errServer;

  /// No description provided for @errRateLimited.
  ///
  /// In en, this message translates to:
  /// **'Too many requests. Wait a moment.'**
  String get errRateLimited;

  /// No description provided for @errInvalid.
  ///
  /// In en, this message translates to:
  /// **'The server sent data the app could not read.'**
  String get errInvalid;

  /// No description provided for @errTooLarge.
  ///
  /// In en, this message translates to:
  /// **'The subtitle file is too large.'**
  String get errTooLarge;

  /// No description provided for @errNotFound.
  ///
  /// In en, this message translates to:
  /// **'Not found.'**
  String get errNotFound;

  /// No description provided for @errUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unexpected error.'**
  String get errUnknown;

  /// No description provided for @play.
  ///
  /// In en, this message translates to:
  /// **'Play'**
  String get play;

  /// No description provided for @pause.
  ///
  /// In en, this message translates to:
  /// **'Pause'**
  String get pause;

  /// No description provided for @seekBack10.
  ///
  /// In en, this message translates to:
  /// **'Back 10 seconds'**
  String get seekBack10;

  /// No description provided for @seekForward10.
  ///
  /// In en, this message translates to:
  /// **'Forward 10 seconds'**
  String get seekForward10;

  /// No description provided for @loopLine.
  ///
  /// In en, this message translates to:
  /// **'Loop this line'**
  String get loopLine;

  /// No description provided for @stopLoop.
  ///
  /// In en, this message translates to:
  /// **'Stop looping'**
  String get stopLoop;

  /// No description provided for @loopOn.
  ///
  /// In en, this message translates to:
  /// **'Looping this line'**
  String get loopOn;

  /// No description provided for @transcript.
  ///
  /// In en, this message translates to:
  /// **'Transcript'**
  String get transcript;

  /// No description provided for @transcriptEmpty.
  ///
  /// In en, this message translates to:
  /// **'There is no transcript for this video.'**
  String get transcriptEmpty;

  /// No description provided for @subtitleStyle.
  ///
  /// In en, this message translates to:
  /// **'Style'**
  String get subtitleStyle;

  /// No description provided for @styleBox.
  ///
  /// In en, this message translates to:
  /// **'Box'**
  String get styleBox;

  /// No description provided for @styleShadow.
  ///
  /// In en, this message translates to:
  /// **'Shadow'**
  String get styleShadow;

  /// No description provided for @previousLine.
  ///
  /// In en, this message translates to:
  /// **'Previous line'**
  String get previousLine;

  /// No description provided for @nextLine.
  ///
  /// In en, this message translates to:
  /// **'Next line'**
  String get nextLine;

  /// No description provided for @videoPosition.
  ///
  /// In en, this message translates to:
  /// **'Video position'**
  String get videoPosition;

  /// No description provided for @settingsHint.
  ///
  /// In en, this message translates to:
  /// **'Swipe the subtitles left or right to jump between lines. Double-tap the video to skip 10 seconds.'**
  String get settingsHint;

  /// No description provided for @signInScanHint.
  ///
  /// In en, this message translates to:
  /// **'Scan with your phone, sign in there and approve this TV. Or open pisheyar.com/device and type the code.'**
  String get signInScanHint;

  /// No description provided for @modeDualShort.
  ///
  /// In en, this message translates to:
  /// **'EN + FA'**
  String get modeDualShort;

  /// No description provided for @styleSoft.
  ///
  /// In en, this message translates to:
  /// **'Soft'**
  String get styleSoft;

  /// No description provided for @unlockControls.
  ///
  /// In en, this message translates to:
  /// **'Unlock controls'**
  String get unlockControls;

  /// No description provided for @lockControls.
  ///
  /// In en, this message translates to:
  /// **'Lock controls'**
  String get lockControls;

  /// No description provided for @playerTools.
  ///
  /// In en, this message translates to:
  /// **'More'**
  String get playerTools;

  /// No description provided for @playbackSpeed.
  ///
  /// In en, this message translates to:
  /// **'Speed'**
  String get playbackSpeed;

  /// No description provided for @abSetA.
  ///
  /// In en, this message translates to:
  /// **'A-B repeat: set A'**
  String get abSetA;

  /// No description provided for @abSetB.
  ///
  /// In en, this message translates to:
  /// **'A-B repeat: set B'**
  String get abSetB;

  /// No description provided for @abClear.
  ///
  /// In en, this message translates to:
  /// **'Clear A-B repeat'**
  String get abClear;

  /// No description provided for @transcriptNow.
  ///
  /// In en, this message translates to:
  /// **'Now'**
  String get transcriptNow;

  /// No description provided for @searchVideos.
  ///
  /// In en, this message translates to:
  /// **'Search my videos'**
  String get searchVideos;

  /// No description provided for @filterAll.
  ///
  /// In en, this message translates to:
  /// **'All'**
  String get filterAll;

  /// No description provided for @filterInProgress.
  ///
  /// In en, this message translates to:
  /// **'In progress'**
  String get filterInProgress;

  /// No description provided for @filterWatched.
  ///
  /// In en, this message translates to:
  /// **'Watched'**
  String get filterWatched;

  /// No description provided for @openGuide.
  ///
  /// In en, this message translates to:
  /// **'How to get your first videos'**
  String get openGuide;

  /// No description provided for @replayIntro.
  ///
  /// In en, this message translates to:
  /// **'Show the introduction again'**
  String get replayIntro;

  /// No description provided for @replayIntroBody.
  ///
  /// In en, this message translates to:
  /// **'Five short pages about what Pisheyar does and how to start.'**
  String get replayIntroBody;

  /// No description provided for @noMatches.
  ///
  /// In en, this message translates to:
  /// **'Nothing found'**
  String get noMatches;

  /// No description provided for @noMatchesBody.
  ///
  /// In en, this message translates to:
  /// **'Try another word or clear the filters.'**
  String get noMatchesBody;

  /// No description provided for @continueWatching.
  ///
  /// In en, this message translates to:
  /// **'Continue watching'**
  String get continueWatching;

  /// No description provided for @timeLeft.
  ///
  /// In en, this message translates to:
  /// **'{time} left'**
  String timeLeft(Object time);

  /// No description provided for @guideTitle.
  ///
  /// In en, this message translates to:
  /// **'Help and guide'**
  String get guideTitle;

  /// No description provided for @searchGuide.
  ///
  /// In en, this message translates to:
  /// **'Search the guide'**
  String get searchGuide;

  /// No description provided for @skip.
  ///
  /// In en, this message translates to:
  /// **'Skip'**
  String get skip;

  /// No description provided for @next.
  ///
  /// In en, this message translates to:
  /// **'Next'**
  String get next;

  /// No description provided for @getStarted.
  ///
  /// In en, this message translates to:
  /// **'Get started'**
  String get getStarted;

  /// No description provided for @howItWorks.
  ///
  /// In en, this message translates to:
  /// **'How does Pisheyar work?'**
  String get howItWorks;

  /// No description provided for @appearance.
  ///
  /// In en, this message translates to:
  /// **'Appearance'**
  String get appearance;

  /// No description provided for @account.
  ///
  /// In en, this message translates to:
  /// **'Account'**
  String get account;

  /// No description provided for @help.
  ///
  /// In en, this message translates to:
  /// **'Help'**
  String get help;

  /// No description provided for @guideHint.
  ///
  /// In en, this message translates to:
  /// **'What Pisheyar is, how to make subtitles, sign in, use the player, troubleshooting.'**
  String get guideHint;

  /// No description provided for @subtitleSettingsHint.
  ///
  /// In en, this message translates to:
  /// **'Mode, style, size and position of the subtitles.'**
  String get subtitleSettingsHint;

  /// No description provided for @community.
  ///
  /// In en, this message translates to:
  /// **'Community'**
  String get community;

  /// No description provided for @learn.
  ///
  /// In en, this message translates to:
  /// **'Learn'**
  String get learn;

  /// No description provided for @searchCommunity.
  ///
  /// In en, this message translates to:
  /// **'Search shared subtitles'**
  String get searchCommunity;

  /// No description provided for @tabForYou.
  ///
  /// In en, this message translates to:
  /// **'For you'**
  String get tabForYou;

  /// No description provided for @tabLatest.
  ///
  /// In en, this message translates to:
  /// **'Latest'**
  String get tabLatest;

  /// No description provided for @tabTop.
  ///
  /// In en, this message translates to:
  /// **'Top'**
  String get tabTop;

  /// No description provided for @tabFollowing.
  ///
  /// In en, this message translates to:
  /// **'Following'**
  String get tabFollowing;

  /// No description provided for @followingEmpty.
  ///
  /// In en, this message translates to:
  /// **'Nobody followed yet'**
  String get followingEmpty;

  /// No description provided for @followingEmptyBody.
  ///
  /// In en, this message translates to:
  /// **'Follow contributors and their new subtitles appear here.'**
  String get followingEmptyBody;

  /// No description provided for @topContributors.
  ///
  /// In en, this message translates to:
  /// **'Top contributors'**
  String get topContributors;

  /// No description provided for @communityMember.
  ///
  /// In en, this message translates to:
  /// **'Pisheyar member'**
  String get communityMember;

  /// No description provided for @openPost.
  ///
  /// In en, this message translates to:
  /// **'Open'**
  String get openPost;

  /// No description provided for @star.
  ///
  /// In en, this message translates to:
  /// **'Star'**
  String get star;

  /// No description provided for @comments.
  ///
  /// In en, this message translates to:
  /// **'Comments'**
  String get comments;

  /// No description provided for @save.
  ///
  /// In en, this message translates to:
  /// **'Save'**
  String get save;

  /// No description provided for @share.
  ///
  /// In en, this message translates to:
  /// **'Share'**
  String get share;

  /// No description provided for @actionFailed.
  ///
  /// In en, this message translates to:
  /// **'That did not work. Check your connection and try again.'**
  String get actionFailed;

  /// No description provided for @timeNow.
  ///
  /// In en, this message translates to:
  /// **'now'**
  String get timeNow;

  /// No description provided for @timeMinutes.
  ///
  /// In en, this message translates to:
  /// **'{n} min ago'**
  String timeMinutes(int n);

  /// No description provided for @timeHours.
  ///
  /// In en, this message translates to:
  /// **'{n} h ago'**
  String timeHours(int n);

  /// No description provided for @timeDays.
  ///
  /// In en, this message translates to:
  /// **'{n} d ago'**
  String timeDays(int n);

  /// No description provided for @officialRoadmap.
  ///
  /// In en, this message translates to:
  /// **'Official'**
  String get officialRoadmap;

  /// No description provided for @communityRoadmap.
  ///
  /// In en, this message translates to:
  /// **'Community'**
  String get communityRoadmap;

  /// No description provided for @report.
  ///
  /// In en, this message translates to:
  /// **'Report'**
  String get report;

  /// No description provided for @reportBody.
  ///
  /// In en, this message translates to:
  /// **'Tell us what is wrong. The Pisheyar team reviews every report.'**
  String get reportBody;

  /// No description provided for @reportNote.
  ///
  /// In en, this message translates to:
  /// **'Add a note (optional)'**
  String get reportNote;

  /// No description provided for @reportSend.
  ///
  /// In en, this message translates to:
  /// **'Send report'**
  String get reportSend;

  /// No description provided for @reportThanks.
  ///
  /// In en, this message translates to:
  /// **'Thank you. We will review it.'**
  String get reportThanks;

  /// No description provided for @reportWrong.
  ///
  /// In en, this message translates to:
  /// **'Wrong or poor translation'**
  String get reportWrong;

  /// No description provided for @reportIrrelevant.
  ///
  /// In en, this message translates to:
  /// **'Not related to the video'**
  String get reportIrrelevant;

  /// No description provided for @reportPolitical.
  ///
  /// In en, this message translates to:
  /// **'Political content'**
  String get reportPolitical;

  /// No description provided for @reportAdult.
  ///
  /// In en, this message translates to:
  /// **'Adult content'**
  String get reportAdult;

  /// No description provided for @reportSpam.
  ///
  /// In en, this message translates to:
  /// **'Spam or advertising'**
  String get reportSpam;

  /// No description provided for @reportCopyright.
  ///
  /// In en, this message translates to:
  /// **'Copyright'**
  String get reportCopyright;

  /// No description provided for @reportOther.
  ///
  /// In en, this message translates to:
  /// **'Something else'**
  String get reportOther;

  /// No description provided for @playWithSubtitles.
  ///
  /// In en, this message translates to:
  /// **'Play with these subtitles'**
  String get playWithSubtitles;

  /// No description provided for @cannotPlayShared.
  ///
  /// In en, this message translates to:
  /// **'This video cannot be played in the app yet.'**
  String get cannotPlayShared;

  /// No description provided for @subtitleTracks.
  ///
  /// In en, this message translates to:
  /// **'Subtitle tracks'**
  String get subtitleTracks;

  /// No description provided for @follow.
  ///
  /// In en, this message translates to:
  /// **'Follow'**
  String get follow;

  /// No description provided for @following.
  ///
  /// In en, this message translates to:
  /// **'Following'**
  String get following;

  /// No description provided for @followers.
  ///
  /// In en, this message translates to:
  /// **'Followers'**
  String get followers;

  /// No description provided for @sharedItems.
  ///
  /// In en, this message translates to:
  /// **'Shared'**
  String get sharedItems;

  /// No description provided for @points.
  ///
  /// In en, this message translates to:
  /// **'Points'**
  String get points;

  /// No description provided for @noComments.
  ///
  /// In en, this message translates to:
  /// **'No comments yet. Be the first.'**
  String get noComments;

  /// No description provided for @addComment.
  ///
  /// In en, this message translates to:
  /// **'Write a comment'**
  String get addComment;

  /// No description provided for @send.
  ///
  /// In en, this message translates to:
  /// **'Send'**
  String get send;

  /// No description provided for @learnSoon.
  ///
  /// In en, this message translates to:
  /// **'Learning paths are coming soon'**
  String get learnSoon;

  /// No description provided for @learnSoonBody.
  ///
  /// In en, this message translates to:
  /// **'Ordered video courses on programming, science, design, music, business and more, each lesson with Persian subtitles.'**
  String get learnSoonBody;

  /// No description provided for @searchRoadmaps.
  ///
  /// In en, this message translates to:
  /// **'Search courses and subjects'**
  String get searchRoadmaps;

  /// No description provided for @lessonsCount.
  ///
  /// In en, this message translates to:
  /// **'{n} lessons'**
  String lessonsCount(int n);

  /// No description provided for @lessonsDone.
  ///
  /// In en, this message translates to:
  /// **'{done} of {total} lessons done'**
  String lessonsDone(int done, int total);

  /// No description provided for @lessonDone.
  ///
  /// In en, this message translates to:
  /// **'done'**
  String get lessonDone;

  /// No description provided for @markDone.
  ///
  /// In en, this message translates to:
  /// **'Mark as done'**
  String get markDone;

  /// No description provided for @markNotDone.
  ///
  /// In en, this message translates to:
  /// **'Mark as not done'**
  String get markNotDone;

  /// No description provided for @startRoadmap.
  ///
  /// In en, this message translates to:
  /// **'Start lesson 1'**
  String get startRoadmap;

  /// No description provided for @continueRoadmap.
  ///
  /// In en, this message translates to:
  /// **'Continue'**
  String get continueRoadmap;

  /// No description provided for @watchAgain.
  ///
  /// In en, this message translates to:
  /// **'Watch again'**
  String get watchAgain;

  /// No description provided for @pickVideo.
  ///
  /// In en, this message translates to:
  /// **'Pick a video'**
  String get pickVideo;

  /// No description provided for @pickVideoBody.
  ///
  /// In en, this message translates to:
  /// **'Choose a video from the list to watch it here with its subtitles.'**
  String get pickVideoBody;
}

class _L10nDelegate extends LocalizationsDelegate<L10n> {
  const _L10nDelegate();

  @override
  Future<L10n> load(Locale locale) {
    return SynchronousFuture<L10n>(lookupL10n(locale));
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['en', 'fa'].contains(locale.languageCode);

  @override
  bool shouldReload(_L10nDelegate old) => false;
}

L10n lookupL10n(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'en':
      return L10nEn();
    case 'fa':
      return L10nFa();
  }

  throw FlutterError(
    'L10n.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
