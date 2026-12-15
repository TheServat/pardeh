import '../domain/entities.dart';

/// Where word meanings come from. The Hub has no dictionary endpoint yet, so production uses [NoMeaningSource] and the
/// word card falls back to the translation of the tapped line; demo builds ship a small canned dictionary.
abstract interface class MeaningSource {
  /// The meaning of [word] (already stripped of punctuation) in [language] ('en' or 'fa'), or null when unknown.
  Future<WordMeaning?> lookup(String word, String language);
}

class NoMeaningSource implements MeaningSource {
  const NoMeaningSource();

  @override
  Future<WordMeaning?> lookup(String word, String language) async => null;
}
