// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class L10nEn extends L10n {
  L10nEn([String locale = 'en']) : super(locale);

  @override
  String get appName => 'Pisheyar';

  @override
  String get signInTitle => 'Your videos, your subtitles';

  @override
  String get signInSubtitle =>
      'Sign in with your Pisheyar account to see the videos you subtitled on the desktop app.';

  @override
  String get signInButton => 'Sign in with Pisheyar';

  @override
  String get signInGoogleHint =>
      'You can also sign in with Google, Telegram or Bale.';

  @override
  String get signInWaitingTitle => 'Approve this device';

  @override
  String get signInInstructions =>
      'A browser page opened. Sign in there (email, Google, Telegram or Bale) and approve the code below. If it did not open, tap the button and enter the code.';

  @override
  String get signInCodeLabel => 'Your code';

  @override
  String get signInOpenBrowser => 'Open the sign-in page';

  @override
  String get signInCancel => 'Cancel';

  @override
  String get signInDenied => 'The request was denied in the browser.';

  @override
  String get signInExpired => 'The code expired. Start again.';

  @override
  String get signInFailed =>
      'Sign-in could not be completed. Check your connection and try again.';

  @override
  String get myVideos => 'My videos';

  @override
  String get emptyTitle => 'No videos yet';

  @override
  String get emptyBody =>
      'Generate subtitles for a YouTube video in the Pisheyar desktop app and sign in there with the same account. It will show up here.';

  @override
  String get offlineBanner => 'You are offline. Showing saved videos.';

  @override
  String get offlineEmpty =>
      'You are offline and nothing is saved yet. Connect once to load your videos.';

  @override
  String get errorTitle => 'Something went wrong';

  @override
  String get retry => 'Try again';

  @override
  String percentValue(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString%';
  }

  @override
  String progressPercent(int percent) {
    final intl.NumberFormat percentNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String percentString = percentNumberFormat.format(percent);

    return '$percentString% watched';
  }

  @override
  String durationHm(int hours, int minutes) {
    final intl.NumberFormat hoursNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String hoursString = hoursNumberFormat.format(hours);
    final intl.NumberFormat minutesNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String minutesString = minutesNumberFormat.format(minutes);

    return '${hoursString}h ${minutesString}m';
  }

  @override
  String durationMin(int minutes) {
    final intl.NumberFormat minutesNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String minutesString = minutesNumberFormat.format(minutes);

    return '$minutesString min';
  }

  @override
  String videoSemantics(Object title, Object duration, Object progress) {
    return '$title, $duration, $progress';
  }

  @override
  String get subtitlesDual => 'English and Persian';

  @override
  String get subtitlesEn => 'English';

  @override
  String get subtitlesFa => 'Persian';

  @override
  String get subtitlesOff => 'Off';

  @override
  String get subtitleSettings => 'Subtitle settings';

  @override
  String get subtitleMode => 'Subtitles';

  @override
  String get textSize => 'Text size';

  @override
  String get subtitlePosition => 'Position';

  @override
  String get positionLow => 'Low';

  @override
  String get positionHigh => 'High';

  @override
  String get fullscreen => 'Full screen';

  @override
  String get exitFullscreen => 'Exit full screen';

  @override
  String get communitySubtitles => 'Community subtitles';

  @override
  String get communityBody =>
      'Subtitles shared by other people for this video.';

  @override
  String get communityEmpty => 'No community subtitles for this video.';

  @override
  String get communityUse => 'Use these subtitles';

  @override
  String get ownSubtitles => 'My subtitles';

  @override
  String get noSubtitles => 'No subtitles for this video yet.';

  @override
  String get subtitlesLoading => 'Loading subtitles';

  @override
  String get subtitlesFailed => 'Subtitles could not be loaded.';

  @override
  String get subtitlesFromCommunity => 'Community subtitles';

  @override
  String get wordCardTitle => 'Word';

  @override
  String get wordCardTranslation => 'Line translation';

  @override
  String get wordCardNone => 'No translation available for this line.';

  @override
  String get close => 'Close';

  @override
  String get playerUnavailable => 'This video cannot be played in the app.';

  @override
  String get openInYouTube => 'Open on YouTube';

  @override
  String get back => 'Back';

  @override
  String get settings => 'Settings';

  @override
  String get language => 'Language';

  @override
  String get persian => 'Persian';

  @override
  String get english => 'English';

  @override
  String get theme => 'Theme';

  @override
  String get themeSystem => 'System';

  @override
  String get themeLight => 'Light';

  @override
  String get themeDark => 'Dark';

  @override
  String get signOut => 'Sign out';

  @override
  String get signOutConfirm =>
      'Sign out of this device? Saved videos stay on the phone.';

  @override
  String get cancel => 'Cancel';

  @override
  String get about => 'About';

  @override
  String versionLabel(Object version) {
    return 'Version $version';
  }

  @override
  String signedInAs(Object name) {
    return 'Signed in as $name';
  }

  @override
  String get errNetwork => 'No connection to the Pisheyar server.';

  @override
  String get errTimeout => 'The server took too long to answer.';

  @override
  String get errServer => 'The server had a problem. Try again later.';

  @override
  String get errRateLimited => 'Too many requests. Wait a moment.';

  @override
  String get errInvalid => 'The server sent data the app could not read.';

  @override
  String get errTooLarge => 'The subtitle file is too large.';

  @override
  String get errNotFound => 'Not found.';

  @override
  String get errUnknown => 'Unexpected error.';

  @override
  String get play => 'Play';

  @override
  String get pause => 'Pause';

  @override
  String get seekBack10 => 'Back 10 seconds';

  @override
  String get seekForward10 => 'Forward 10 seconds';

  @override
  String get loopLine => 'Loop this line';

  @override
  String get stopLoop => 'Stop looping';

  @override
  String get loopOn => 'Looping this line';

  @override
  String get transcript => 'Transcript';

  @override
  String get transcriptEmpty => 'There is no transcript for this video.';

  @override
  String get subtitleStyle => 'Style';

  @override
  String get styleBox => 'Box';

  @override
  String get styleShadow => 'Shadow';

  @override
  String get previousLine => 'Previous line';

  @override
  String get nextLine => 'Next line';

  @override
  String get videoPosition => 'Video position';

  @override
  String get settingsHint =>
      'Swipe the subtitles left or right to jump between lines. Double-tap the video to skip 10 seconds.';

  @override
  String get signInScanHint =>
      'Scan with your phone, sign in there and approve this TV. Or open pisheyar.com/device and type the code.';

  @override
  String get modeDualShort => 'EN + FA';

  @override
  String get styleSoft => 'Soft';

  @override
  String get unlockControls => 'Unlock controls';

  @override
  String get lockControls => 'Lock controls';

  @override
  String get playerTools => 'More';

  @override
  String get playbackSpeed => 'Speed';

  @override
  String get abSetA => 'A-B repeat: set A';

  @override
  String get abSetB => 'A-B repeat: set B';

  @override
  String get abClear => 'Clear A-B repeat';

  @override
  String get transcriptNow => 'Now';

  @override
  String get searchVideos => 'Search my videos';

  @override
  String get filterAll => 'All';

  @override
  String get filterInProgress => 'In progress';

  @override
  String get filterWatched => 'Watched';

  @override
  String get openGuide => 'How to get your first videos';

  @override
  String get replayIntro => 'Show the introduction again';

  @override
  String get replayIntroBody =>
      'Five short pages about what Pisheyar does and how to start.';

  @override
  String get noMatches => 'Nothing found';

  @override
  String get noMatchesBody => 'Try another word or clear the filters.';

  @override
  String get continueWatching => 'Continue watching';

  @override
  String timeLeft(Object time) {
    return '$time left';
  }

  @override
  String get guideTitle => 'Help and guide';

  @override
  String get searchGuide => 'Search the guide';

  @override
  String get skip => 'Skip';

  @override
  String get next => 'Next';

  @override
  String get getStarted => 'Get started';

  @override
  String get howItWorks => 'How does Pisheyar work?';

  @override
  String get appearance => 'Appearance';

  @override
  String get account => 'Account';

  @override
  String get help => 'Help';

  @override
  String get guideHint =>
      'What Pisheyar is, how to make subtitles, sign in, use the player, troubleshooting.';

  @override
  String get subtitleSettingsHint =>
      'Mode, style, size and position of the subtitles.';

  @override
  String get community => 'Community';

  @override
  String get learn => 'Learn';

  @override
  String get searchCommunity => 'Search shared subtitles';

  @override
  String get tabForYou => 'For you';

  @override
  String get tabLatest => 'Latest';

  @override
  String get tabTop => 'Top';

  @override
  String get tabFollowing => 'Following';

  @override
  String get followingEmpty => 'Nobody followed yet';

  @override
  String get followingEmptyBody =>
      'Follow contributors and their new subtitles appear here.';

  @override
  String get topContributors => 'Top contributors';

  @override
  String get communityMember => 'Pisheyar member';

  @override
  String get openPost => 'Open';

  @override
  String get star => 'Star';

  @override
  String get comments => 'Comments';

  @override
  String get save => 'Save';

  @override
  String get share => 'Share';

  @override
  String get actionFailed =>
      'That did not work. Check your connection and try again.';

  @override
  String get timeNow => 'now';

  @override
  String timeMinutes(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString min ago';
  }

  @override
  String timeHours(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString h ago';
  }

  @override
  String timeDays(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString d ago';
  }

  @override
  String get officialRoadmap => 'Official';

  @override
  String get communityRoadmap => 'Community';

  @override
  String get report => 'Report';

  @override
  String get reportBody =>
      'Tell us what is wrong. The Pisheyar team reviews every report.';

  @override
  String get reportNote => 'Add a note (optional)';

  @override
  String get reportSend => 'Send report';

  @override
  String get reportThanks => 'Thank you. We will review it.';

  @override
  String get reportWrong => 'Wrong or poor translation';

  @override
  String get reportIrrelevant => 'Not related to the video';

  @override
  String get reportPolitical => 'Political content';

  @override
  String get reportAdult => 'Adult content';

  @override
  String get reportSpam => 'Spam or advertising';

  @override
  String get reportCopyright => 'Copyright';

  @override
  String get reportOther => 'Something else';

  @override
  String get playWithSubtitles => 'Play with these subtitles';

  @override
  String get cannotPlayShared => 'This video cannot be played in the app yet.';

  @override
  String get subtitleTracks => 'Subtitle tracks';

  @override
  String get follow => 'Follow';

  @override
  String get following => 'Following';

  @override
  String get followers => 'Followers';

  @override
  String get sharedItems => 'Shared';

  @override
  String get points => 'Points';

  @override
  String get noComments => 'No comments yet. Be the first.';

  @override
  String get addComment => 'Write a comment';

  @override
  String get send => 'Send';

  @override
  String get learnSoon => 'Learning paths are coming soon';

  @override
  String get learnSoonBody =>
      'Ordered video courses on programming, science, design, music, business and more, each lesson with Persian subtitles.';

  @override
  String get searchRoadmaps => 'Search courses and subjects';

  @override
  String lessonsCount(int n) {
    final intl.NumberFormat nNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String nString = nNumberFormat.format(n);

    return '$nString lessons';
  }

  @override
  String lessonsDone(int done, int total) {
    final intl.NumberFormat doneNumberFormat = intl.NumberFormat.decimalPattern(
      localeName,
    );
    final String doneString = doneNumberFormat.format(done);
    final intl.NumberFormat totalNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String totalString = totalNumberFormat.format(total);

    return '$doneString of $totalString lessons done';
  }

  @override
  String get lessonDone => 'done';

  @override
  String get markDone => 'Mark as done';

  @override
  String get markNotDone => 'Mark as not done';

  @override
  String get startRoadmap => 'Start lesson 1';

  @override
  String get continueRoadmap => 'Continue';

  @override
  String get watchAgain => 'Watch again';

  @override
  String get pickVideo => 'Pick a video';

  @override
  String get pickVideoBody =>
      'Choose a video from the list to watch it here with its subtitles.';
}
