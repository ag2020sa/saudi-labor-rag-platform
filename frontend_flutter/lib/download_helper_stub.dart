Future<void> downloadTextFile({
  required String fileName,
  required String content,
  String contentType = 'application/json;charset=utf-8',
}) async {
  throw UnsupportedError('File download is only available on web builds.');
}
