import 'dart:io';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'api_client.dart';

Future<String> downloadAndOpenPdf(
  ApiClient api,
  String endpoint,
  String filename, {
  bool openAfterDownload = true,
}) async {
  final resp = await api.dio.get<List<int>>(
    endpoint,
    options: Options(responseType: ResponseType.bytes),
  );
  final bytes = resp.data ?? [];
  if (kIsWeb) {
    return 'Downloaded ${bytes.length} bytes ($filename)';
  }
  final dir = await getTemporaryDirectory();
  final file = File('${dir.path}/$filename');
  await file.writeAsBytes(bytes, flush: true);
  if (openAfterDownload) {
    await OpenFilex.open(file.path);
  }
  return file.path;
}

Future<void> sharePdfFile(
  ApiClient api,
  String endpoint,
  String filename, {
  String? subject,
  String? text,
}) async {
  if (kIsWeb) {
    await downloadAndOpenPdf(api, endpoint, filename, openAfterDownload: false);
    return;
  }
  final path = await downloadAndOpenPdf(api, endpoint, filename, openAfterDownload: false);
  await SharePlus.instance.share(
    ShareParams(
      files: [XFile(path, mimeType: 'application/pdf', name: filename)],
      subject: subject,
      text: text,
    ),
  );
}
