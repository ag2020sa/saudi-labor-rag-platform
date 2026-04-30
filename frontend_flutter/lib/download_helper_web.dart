import 'dart:html' as html;

Future<void> downloadTextFile({
  required String fileName,
  required String content,
  String contentType = 'application/json;charset=utf-8',
}) async {
  final blob = html.Blob(<String>[content], contentType);
  final url = html.Url.createObjectUrlFromBlob(blob);
  final anchor = html.AnchorElement(href: url)
    ..download = fileName
    ..style.display = 'none';

  html.document.body?.children.add(anchor);
  anchor.click();
  anchor.remove();
  html.Url.revokeObjectUrl(url);
}
