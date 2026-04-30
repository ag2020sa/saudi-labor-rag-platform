import 'package:flutter_test/flutter_test.dart';
import 'package:frontend_flutter/main.dart';

void main() {
  test('parses answer provenance metadata into user-facing labels', () {
    final provenance = AnswerProvenance.fromMetadata({
      'answer_primary_source_type': 'official_excerpt',
      'answer_primary_source_trust': 'trusted_official_excerpt',
      'answer_used_official_excerpt': true,
    });

    expect(provenance.sourceLabel, 'مقتطف رسمي مباشر');
    expect(provenance.trustLabel, 'وثوق مرتفع');
    expect(provenance.usedOfficialExcerpt, isTrue);
  });

  test('parses answer confidence metadata into user-facing labels', () {
    final confidence = AnswerConfidence.fromMetadata({
      'answer_confidence_level': 'high',
      'answer_confidence_reason': 'trusted_official_excerpt',
    });

    expect(confidence.label, 'ثقة مرتفعة');
    expect(
      confidence.explanation,
      'تم بناء الجواب على مقتطف عربي رسمي موثوق ومباشر من المصدر الأساسي.',
    );
  });

  test('parses retrieval diagnostics metadata into admin-friendly labels', () {
    final diagnostics = RetrievalDiagnostic.listFromMetadata({
      'retrieval_diagnostics': [
        {
          'rank': 1,
          'chunk_id': 'end-of-service-award:official_excerpt:1',
          'document_id': 'end-of-service-award',
          'title': 'نهاية الخدمة',
          'section_type': 'official_excerpt',
          'score': 0.92,
          'vector_score': 0.81,
          'selected_for_answer': true,
          'selected_for_citation': true,
          'is_primary_answer_context': true,
          'source_trust': 'trusted_official_excerpt',
        },
      ],
    });

    expect(diagnostics, hasLength(1));
    expect(diagnostics.first.sourceLabel, 'رسمي مباشر');
    expect(diagnostics.first.trustLabel, 'رسمي موثوق');
    expect(diagnostics.first.isPrimaryAnswerContext, isTrue);
  });

  test('parses query trace timeline metadata into ordered steps', () {
    final steps = QueryTraceStep.listFromMetadata({
      'query_trace_timeline': [
        {
          'step': 'request_received',
          'title': 'استلام السؤال',
          'status': 'ok',
          'detail': 'تم استلام السؤال وتجهيزه للمعالجة.',
        },
        {
          'step': 'confidence_assessment',
          'title': 'تقدير الثقة',
          'status': 'warning',
          'detail': 'مستوى الثقة: operational بسبب curated_arabic_summary.',
        },
      ],
    });

    expect(steps, hasLength(2));
    expect(steps.first.title, 'استلام السؤال');
    expect(steps.last.status, 'warning');
  });

  test('extracts download filename from content-disposition header', () {
    expect(
      resolveDownloadFileName(
        'attachment; filename="audit-export-123.json"',
        fallback: 'fallback.json',
      ),
      'audit-export-123.json',
    );
    expect(
      resolveDownloadFileName(null, fallback: 'fallback.json'),
      'fallback.json',
    );
  });

  test('parses audit event summary metadata for admin history view', () {
    final event = AuditEventSummaryModel.fromJson({
      'audit_event_id': 'audit-123',
      'query_text': 'ما هي الإجازة السنوية؟',
      'provider': 'ollama',
      'status': 'ok',
      'latency_ms': 142,
      'source_scope': 'saudi_labor_law',
      'access_decision': 'allowed',
      'access_reason': 'policy_allowed',
    });

    expect(event.auditEventId, 'audit-123');
    expect(event.statusLabel, 'نجاح');
    expect(event.decisionLabel, 'مسموح');
  });

  test('parses audit event detail snapshot for admin detail view', () {
    final detail = AuditEventDetailModel.fromJson({
      'audit_event_id': 'audit-456',
      'query_text': 'ما هي مكافأة نهاية الخدمة؟',
      'provider': 'ollama',
      'status': 'ok',
      'latency_ms': 188,
      'access_decision': 'allowed',
      'access_reason': 'policy_allowed',
      'metadata': {
        'answer_confidence_level': 'high',
        'query_trace_timeline': [
          {
            'step': 'request_received',
            'title': 'استلام السؤال',
            'status': 'ok',
            'detail': 'تم استلام السؤال.',
          },
        ],
        'response_snapshot': {
          'status': 'ok',
          'answer_brief': 'تُصرف مكافأة نهاية الخدمة وفق مدة الخدمة.',
          'citations': [
            {
              'chunk_id': 'end-of-service-award:official_excerpt:1',
              'section_type': 'official_excerpt',
              'title': 'مكافأة نهاية الخدمة',
              'snippet': 'يستحق العامل...',
              'score': 0.91,
              'source_url': 'https://example.com',
            },
          ],
        },
      },
    });

    expect(detail.auditEventId, 'audit-456');
    expect(detail.answerSnapshot.answerBrief, contains('مكافأة نهاية الخدمة'));
    expect(detail.answerSnapshot.citations, hasLength(1));
    expect(
      QueryTraceStep.listFromMetadata(detail.metadata).first.title,
      'استلام السؤال',
    );
  });

  test('derives comparison metrics from audit event detail metadata', () {
    final detail = AuditEventDetailModel.fromJson({
      'audit_event_id': 'audit-789',
      'query_text': 'هل يجوز استبدال الإجازة السنوية؟',
      'provider': 'mock',
      'status': 'ok',
      'latency_ms': 90,
      'access_decision': 'allowed',
      'metadata': {
        'answer_confidence_level': 'operational',
        'answer_confidence_reason': 'curated_arabic_summary',
        'answer_primary_source_type': 'content_ar',
        'answer_primary_source_trust': 'curated_arabic_summary',
        'answer_used_official_excerpt': false,
        'retrieval_diagnostics': [
          {'rank': 1, 'chunk_id': 'a', 'document_id': 'doc', 'title': 'A'},
          {'rank': 2, 'chunk_id': 'b', 'document_id': 'doc', 'title': 'B'},
        ],
        'query_trace_timeline': [
          {'step': 'request_received', 'title': 'استلام السؤال'},
          {'step': 'retrieval', 'title': 'الاسترجاع'},
          {'step': 'confidence_assessment', 'title': 'تقدير الثقة'},
        ],
        'response_snapshot': {'status': 'ok', 'citations': []},
      },
    });

    expect(detail.confidence.label, 'ثقة تشغيلية');
    expect(detail.provenance.sourceLabel, 'ملخص عربي منظم');
    expect(detail.retrievalDiagnosticsCount, 2);
    expect(detail.queryTraceStepsCount, 3);
  });

  test('parses background job catalog item into Arabic operator labels', () {
    final job = BackgroundJobCatalogItemModel.fromJson({
      'job_name': 'refresh_source_pack',
      'description': 'Fetch, extract, and rebuild the source pack.',
      'queue': 'celery',
    });

    expect(job.arabicLabel, 'تحديث المعرفة النظامية');
    expect(job.arabicDescription, contains('تحديث المعرفة'));
    expect(job.queue, 'celery');
  });

  test('parses background job run and status responses', () {
    final submitted = BackgroundJobStatusModel.fromRunJson({
      'job_id': 'job-123',
      'job_name': 'eval_rag_demo',
      'status': 'PENDING',
      'submitted': true,
    });
    final finished = BackgroundJobStatusModel.fromStatusJson({
      'job_id': 'job-123',
      'job_name': 'eval_rag_demo',
      'status': 'SUCCESS',
      'ready': true,
      'successful': true,
      'result': {'result': 'pass'},
    });

    expect(submitted.ready, isFalse);
    expect(submitted.statusLabel, 'بانتظار العامل');
    expect(finished.statusLabel, 'نجحت');
    expect(finished.resultPreview, contains('pass'));
  });

  test('classifies admission guidance responses for the UI', () {
    final response = RagResponse.fromJson({
      'answer': 'أهلًا بك. أستطيع مساعدتك في استفسارات نظام العمل السعودي.',
      'answer_brief':
          'أهلًا بك. أستطيع مساعدتك في استفسارات نظام العمل السعودي.',
      'answer_mode': 'brief_only',
      'citations': [],
      'audit_event_id': 'audit-123',
      'status': 'ok',
      'retrieval_metadata': {
        'admission_route': 'greeting_only',
        'retrieved_count': 0,
      },
    });

    expect(response.isGuidanceResponse, isTrue);
    expect(response.guidanceTitle, 'كيف أقدر أساعدك في نظام العمل؟');
    expect(response.guidanceRouteLabel, 'تحية');
  });

  testWidgets('renders product hero content', (tester) async {
    await tester.pumpWidget(const SaudiLaborRagApp());
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('جاهزية المعرفة النظامية'), findsOneWidget);
    expect(find.text('خدمة الموظف'), findsOneWidget);
    expect(find.text('وحدة الامتثال'), findsOneWidget);
    expect(find.text('مؤشرات الالتزام والتشغيل'), findsNothing);
    expect(find.text('ضبط الصلاحيات والسياسات'), findsNothing);
    expect(find.text('اكتب استفسارًا نظاميًا'), findsOneWidget);
    expect(find.text('ستظهر الإجابة النظامية هنا'), findsOneWidget);
  });
}
