import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'download_helper_stub.dart'
    if (dart.library.html) 'download_helper_web.dart';

const String apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://127.0.0.1:8000',
);

void main() {
  runApp(const SaudiLaborRagApp());
}

class SaudiLaborRagApp extends StatelessWidget {
  const SaudiLaborRagApp({super.key});

  @override
  Widget build(BuildContext context) {
    const midnight = Color(0xFF14221D);
    const officialGreen = Color(0xFF0E6B52);
    const sand = Color(0xFFC79B45);

    return MaterialApp(
      title: 'Saudi Labor Compliance Engine',
      debugShowCheckedModeBanner: false,
      locale: const Locale('ar'),
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.light,
        scaffoldBackgroundColor: const Color(0xFFF8FAF7),
        colorScheme: ColorScheme.fromSeed(
          seedColor: officialGreen,
          brightness: Brightness.light,
        ),
        textTheme: TextTheme(
          displayLarge: GoogleFonts.notoKufiArabic(
            fontSize: 48,
            fontWeight: FontWeight.w800,
            height: 1.1,
            color: midnight,
          ),
          headlineMedium: GoogleFonts.notoKufiArabic(
            fontSize: 28,
            fontWeight: FontWeight.w700,
            height: 1.2,
            color: midnight,
          ),
          titleLarge: GoogleFonts.notoKufiArabic(
            fontSize: 22,
            fontWeight: FontWeight.w700,
            color: midnight,
          ),
          bodyLarge: GoogleFonts.ibmPlexSansArabic(
            fontSize: 16,
            height: 1.7,
            color: const Color(0xFF31433D),
          ),
          bodyMedium: GoogleFonts.ibmPlexSansArabic(
            fontSize: 14,
            height: 1.6,
            color: const Color(0xFF63736D),
          ),
          labelLarge: GoogleFonts.ibmPlexSansArabic(
            fontSize: 14,
            fontWeight: FontWeight.w700,
            color: midnight,
          ),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          hintStyle: const TextStyle(color: Color(0xFF8C9A95)),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(18),
            borderSide: const BorderSide(color: Color(0xFFE2E9E5)),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(18),
            borderSide: const BorderSide(color: Color(0xFFE2E9E5)),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(18),
            borderSide: const BorderSide(color: sand, width: 1.4),
          ),
        ),
      ),
      home: const Directionality(
        textDirection: TextDirection.rtl,
        child: RagHomePage(),
      ),
    );
  }
}

class RagHomePage extends StatefulWidget {
  const RagHomePage({super.key});

  @override
  State<RagHomePage> createState() => _RagHomePageState();
}

class _RagHomePageState extends State<RagHomePage> {
  final TextEditingController _controller = TextEditingController();
  final http.Client _client = http.Client();
  final AppIdentityProfile _businessProfile = const AppIdentityProfile(
    key: 'business',
    label: 'خدمة الموظف',
    userId: 'web-user',
    tenantId: 'demo-tenant',
    projectId: 'saudi-labor-demo',
    roles: ['hr_officer'],
    permissions: ['rag:query'],
  );
  final AppIdentityProfile _adminProfile = const AppIdentityProfile(
    key: 'admin',
    label: 'وحدة الامتثال',
    userId: 'admin-web-user',
    tenantId: 'demo-tenant',
    projectId: 'saudi-labor-demo',
    roles: ['compliance_officer'],
    permissions: ['rag:query', 'audit:read', 'policy:read', 'policy:write'],
  );

  SourceStatus? _sourceStatus;
  ObservabilitySummary? _observabilitySummary;
  List<AuditEventSummaryModel> _auditEvents = const [];
  AuditEventDetailModel? _selectedAuditDetail;
  AuditEventDetailModel? _comparisonAuditDetail;
  PolicySummary? _policySummary;
  PolicyDiffPreview? _policyDiffPreview;
  List<PolicyVersionModel> _policyVersions = const [];
  List<BackgroundJobCatalogItemModel> _backgroundJobs = const [];
  BackgroundJobStatusModel? _lastBackgroundJobStatus;
  RagResponse? _response;
  String? _errorMessage;
  String? _auditMessage;
  String? _auditDetailMessage;
  String? _auditCompareMessage;
  String? _policyMessage;
  String? _backgroundJobMessage;
  bool _loadingStatus = true;
  bool _loadingObservability = true;
  bool _loadingAuditEvents = true;
  bool _loadingAuditDetail = false;
  bool _loadingComparisonAuditDetail = false;
  bool _loadingPolicy = true;
  bool _loadingBackgroundJobs = true;
  bool _submittingRollback = false;
  bool _submittingBackgroundJob = false;
  bool _refreshingBackgroundJobStatus = false;
  bool _submitting = false;
  bool _screenReady = false;
  bool _showAnswerDetail = false;
  bool _showTechDetails = false;
  bool _exportingAuditBundle = false;
  bool _backgroundJobRefreshOption = false;
  String? _downloadingAuditEventId;
  String? _selectedAuditEventId;
  String? _comparisonAuditEventId;
  String? _selectedRollbackVersionId;
  String? _selectedBackgroundJobName;
  final TextEditingController _auditSearchController = TextEditingController();
  String? _auditStatusFilter;
  String? _auditDecisionFilter;
  String? _auditSourceScopeFilter;
  String? _auditActorUserFilter;
  late AppIdentityProfile _activeProfile;
  bool _autoAskRequested = false;

  bool get _canReadAudit => _activeProfile.permissions.contains('audit:read');
  bool get _canReadPolicy => _activeProfile.permissions.contains('policy:read');
  bool get _canWritePolicy =>
      _activeProfile.permissions.contains('policy:write');

  @override
  void initState() {
    super.initState();
    _activeProfile = _resolveInitialProfile();
    _controller.text = _resolveInitialQuery();
    _autoAskRequested = Uri.base.queryParameters['autoAsk'] == '1';
    _loadSourceStatus();
    _refreshAdminPanelsForProfile();
    Future<void>.delayed(const Duration(milliseconds: 120), () {
      if (mounted) {
        setState(() {
          _screenReady = true;
        });
      }
    });
    if (_autoAskRequested) {
      Future<void>.delayed(const Duration(milliseconds: 900), () {
        if (mounted) {
          _submitQuery();
        }
      });
    }
  }

  @override
  void dispose() {
    _client.close();
    _controller.dispose();
    _auditSearchController.dispose();
    super.dispose();
  }

  Future<void> _loadSourceStatus() async {
    setState(() {
      _loadingStatus = true;
      _errorMessage = null;
    });

    try {
      final response = await _client.get(
        Uri.parse('$apiBaseUrl/api/sources/saudi-labor/status'),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _sourceStatus = SourceStatus.fromJson(payload);
        _loadingStatus = false;
      });
    } catch (_) {
      setState(() {
        _loadingStatus = false;
        _errorMessage =
            'تعذر الاتصال بخدمة المصدر. تأكد أن FastAPI يعمل على $apiBaseUrl.';
      });
    }
  }

  Future<void> _loadObservabilitySummary() async {
    if (!_canReadAudit) {
      setState(() {
        _observabilitySummary = null;
        _loadingObservability = false;
      });
      return;
    }

    setState(() {
      _loadingObservability = true;
    });

    try {
      final response = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/observability/summary'),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _observabilitySummary = ObservabilitySummary.fromJson(payload);
        _loadingObservability = false;
      });
    } catch (_) {
      setState(() {
        _loadingObservability = false;
      });
    }
  }

  Future<void> _loadAuditEvents() async {
    if (!_canReadAudit) {
      setState(() {
        _auditEvents = const [];
        _loadingAuditEvents = false;
        _auditMessage = null;
      });
      return;
    }

    setState(() {
      _loadingAuditEvents = true;
      _auditMessage = null;
    });

    try {
      final queryParameters = <String, String>{'limit': '12'};
      if (_auditStatusFilter != null && _auditStatusFilter!.isNotEmpty) {
        queryParameters['status'] = _auditStatusFilter!;
      }
      if (_auditDecisionFilter != null && _auditDecisionFilter!.isNotEmpty) {
        queryParameters['access_decision'] = _auditDecisionFilter!;
      }
      if (_auditSourceScopeFilter != null &&
          _auditSourceScopeFilter!.isNotEmpty) {
        queryParameters['source_scope'] = _auditSourceScopeFilter!;
      }
      if (_auditActorUserFilter != null && _auditActorUserFilter!.isNotEmpty) {
        queryParameters['actor_user_id'] = _auditActorUserFilter!;
      }
      final searchText = _auditSearchController.text.trim();
      if (searchText.isNotEmpty) {
        queryParameters['query_text'] = searchText;
      }

      final response = await _client.get(
        Uri.parse(
          '$apiBaseUrl/api/admin/audit/events',
        ).replace(queryParameters: queryParameters),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      final eventsJson = payload['events'] as List<dynamic>? ?? const [];
      setState(() {
        _auditEvents = eventsJson
            .map(
              (item) =>
                  AuditEventSummaryModel.fromJson(item as Map<String, dynamic>),
            )
            .toList();
        _loadingAuditEvents = false;
      });
    } catch (_) {
      setState(() {
        _loadingAuditEvents = false;
        _auditMessage = 'تعذر تحميل سجل المراجعة الحالي.';
      });
    }
  }

  Future<void> _loadAuditEventDetail(String auditEventId) async {
    if (!_canReadAudit || auditEventId.isEmpty) {
      return;
    }

    setState(() {
      _selectedAuditEventId = auditEventId;
      if (_comparisonAuditEventId == auditEventId) {
        _comparisonAuditEventId = null;
        _comparisonAuditDetail = null;
      }
      _loadingAuditDetail = true;
      _auditDetailMessage = null;
    });

    try {
      final response = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/audit/events/$auditEventId'),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _selectedAuditDetail = AuditEventDetailModel.fromJson(payload);
        _loadingAuditDetail = false;
      });
    } catch (_) {
      setState(() {
        _selectedAuditDetail = null;
        _loadingAuditDetail = false;
        _auditDetailMessage = 'تعذر تحميل تفاصيل الاستعلام المحدد.';
      });
    }
  }

  Future<void> _loadComparisonAuditEventDetail(String auditEventId) async {
    if (!_canReadAudit || auditEventId.isEmpty) {
      return;
    }

    setState(() {
      _comparisonAuditEventId = auditEventId;
      _loadingComparisonAuditDetail = true;
      _auditCompareMessage = null;
    });

    try {
      final response = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/audit/events/$auditEventId'),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _comparisonAuditDetail = AuditEventDetailModel.fromJson(payload);
        _loadingComparisonAuditDetail = false;
      });
    } catch (_) {
      setState(() {
        _comparisonAuditDetail = null;
        _loadingComparisonAuditDetail = false;
        _auditCompareMessage = 'تعذر تحميل الحدث المقارن حاليًا.';
      });
    }
  }

  void _clearAuditFilters() {
    setState(() {
      _auditStatusFilter = null;
      _auditDecisionFilter = null;
      _auditSourceScopeFilter = null;
      _auditActorUserFilter = null;
      _auditSearchController.clear();
    });
    _loadAuditEvents();
  }

  List<DropdownMenuItem<String>> _auditActorFilterItems() {
    final seen = <String>{};
    final items = <DropdownMenuItem<String>>[
      const DropdownMenuItem<String>(value: null, child: Text('كل المستخدمين')),
    ];
    for (final event in _auditEvents) {
      final userId = event.actorUserId;
      if (userId == null || userId.isEmpty || seen.contains(userId)) {
        continue;
      }
      seen.add(userId);
      items.add(DropdownMenuItem<String>(value: userId, child: Text(userId)));
    }
    return items;
  }

  Map<String, String> _adminHeaders() {
    return {
      'X-Auth-User-Id': _activeProfile.userId,
      'X-Auth-Tenant-Id': _activeProfile.tenantId,
      'X-Auth-Project-Id': _activeProfile.projectId,
      'X-Auth-Roles': _activeProfile.roles.join(','),
      'X-Auth-Permissions': _activeProfile.permissions.join(','),
    };
  }

  Future<void> _loadPolicyAdminData() async {
    if (!_canReadPolicy) {
      setState(() {
        _loadingPolicy = false;
        _policySummary = null;
        _policyVersions = const [];
        _policyDiffPreview = null;
        _selectedRollbackVersionId = null;
      });
      return;
    }

    setState(() {
      _loadingPolicy = true;
      _policyMessage = null;
    });

    try {
      final summaryResponse = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/policy/access'),
        headers: _adminHeaders(),
      );
      final versionsResponse = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/policy/access/versions'),
        headers: _adminHeaders(),
      );
      if (summaryResponse.statusCode != 200 ||
          versionsResponse.statusCode != 200) {
        throw Exception('policy_status_failed');
      }

      final summaryPayload =
          jsonDecode(summaryResponse.body) as Map<String, dynamic>;
      final versionsPayload =
          jsonDecode(versionsResponse.body) as Map<String, dynamic>;
      final versionsJson =
          versionsPayload['versions'] as List<dynamic>? ?? const [];
      final versions = versionsJson
          .map(
            (item) => PolicyVersionModel.fromJson(item as Map<String, dynamic>),
          )
          .toList();
      final rollbackCandidate = versions.length > 1
          ? versions[1].versionId
          : (versions.isNotEmpty ? versions.first.versionId : null);

      setState(() {
        _policySummary = PolicySummary.fromJson(summaryPayload);
        _policyVersions = versions;
        _selectedRollbackVersionId = rollbackCandidate;
        _loadingPolicy = false;
      });

      if (versions.length > 1 && rollbackCandidate != null) {
        await _loadPolicyDiffPreview(rollbackCandidate);
      } else {
        setState(() {
          _policyDiffPreview = null;
        });
      }
    } catch (_) {
      setState(() {
        _loadingPolicy = false;
        _policyMessage = 'تعذر تحميل لوحة السياسات الإدارية حاليًا.';
      });
    }
  }

  Future<void> _downloadAuditExportBundle() async {
    final response = _response;
    if (response == null || response.auditEventId.isEmpty) {
      return;
    }
    await _downloadAuditExportBundleById(response.auditEventId);
  }

  Future<void> _downloadAuditExportBundleById(String auditEventId) async {
    if (!_canReadAudit || auditEventId.isEmpty) {
      return;
    }

    setState(() {
      _exportingAuditBundle = true;
      _downloadingAuditEventId = auditEventId;
    });

    try {
      final exportResponse = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/audit/events/$auditEventId/export'),
        headers: _adminHeaders(),
      );
      if (exportResponse.statusCode != 200) {
        throw Exception('status ${exportResponse.statusCode}');
      }

      final fileName = resolveDownloadFileName(
        exportResponse.headers['content-disposition'],
        fallback: 'audit-export-$auditEventId.json',
      );
      await downloadTextFile(
        fileName: fileName,
        content: utf8.decode(exportResponse.bodyBytes),
      );

      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تم تنزيل ملف المراجعة بنجاح.')),
      );
    } catch (_) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تعذر تنزيل ملف المراجعة حاليًا.')),
      );
    } finally {
      if (mounted) {
        setState(() {
          _exportingAuditBundle = false;
          _downloadingAuditEventId = null;
        });
      }
    }
  }

  Future<void> _loadPolicyDiffPreview(String fromVersionId) async {
    final latestVersionId = _policyVersions.isNotEmpty
        ? _policyVersions.first.versionId
        : null;
    if (latestVersionId == null || latestVersionId == fromVersionId) {
      setState(() {
        _policyDiffPreview = null;
      });
      return;
    }

    try {
      final response = await _client.get(
        Uri.parse(
          '$apiBaseUrl/api/admin/policy/access/diff?from_version_id=$fromVersionId&to_version_id=$latestVersionId',
        ),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('diff_failed');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _policyDiffPreview = PolicyDiffPreview.fromJson(payload);
      });
    } catch (_) {
      setState(() {
        _policyDiffPreview = null;
        _policyMessage = 'تعذر تحميل معاينة الفرق بين النسخ الحالية.';
      });
    }
  }

  Future<void> _rollbackSelectedPolicyVersion() async {
    final versionId = _selectedRollbackVersionId;
    if (versionId == null || _submittingRollback || !_canWritePolicy) {
      return;
    }

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: const Color(0xFF0F1A2A),
        title: const Text('تأكيد الاسترجاع'),
        content: const Text(
          'سيتم استرجاع نسخة سياسة سابقة وإنشاء نسخة جديدة توثق هذه العملية. هل تريد المتابعة؟',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('إلغاء'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('استرجاع'),
          ),
        ],
      ),
    );

    if (confirmed != true) {
      return;
    }

    setState(() {
      _submittingRollback = true;
      _policyMessage = null;
    });

    try {
      final response = await _client.post(
        Uri.parse('$apiBaseUrl/api/admin/policy/access/rollback'),
        headers: {..._adminHeaders(), 'Content-Type': 'application/json'},
        body: jsonEncode({
          'version_id': versionId,
          'change_comment': 'Rollback initiated from Flutter admin panel',
        }),
      );
      if (response.statusCode != 200) {
        throw Exception('rollback_failed');
      }

      setState(() {
        _policyMessage = 'تم استرجاع السياسة المحددة بنجاح.';
      });
      await _loadPolicyAdminData();
      await _loadObservabilitySummary();
    } catch (_) {
      setState(() {
        _policyMessage = 'تعذر تنفيذ استرجاع السياسة الحالية.';
      });
    } finally {
      if (mounted) {
        setState(() {
          _submittingRollback = false;
        });
      }
    }
  }

  Future<void> _loadBackgroundJobsCatalog() async {
    if (!_canReadPolicy) {
      setState(() {
        _backgroundJobs = const [];
        _selectedBackgroundJobName = null;
        _lastBackgroundJobStatus = null;
        _loadingBackgroundJobs = false;
        _backgroundJobMessage = null;
      });
      return;
    }

    setState(() {
      _loadingBackgroundJobs = true;
      _backgroundJobMessage = null;
    });

    try {
      final response = await _client.get(
        Uri.parse('$apiBaseUrl/api/admin/jobs/catalog'),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      final jobsJson = payload['jobs'] as List<dynamic>? ?? const [];
      final jobs = jobsJson
          .map(
            (item) => BackgroundJobCatalogItemModel.fromJson(
              item as Map<String, dynamic>,
            ),
          )
          .toList();
      final preferredJob = jobs
          .where((job) => job.jobName == 'refresh_source_pack')
          .cast<BackgroundJobCatalogItemModel?>()
          .firstWhere((job) => job != null, orElse: () => null);
      setState(() {
        _backgroundJobs = jobs;
        _selectedBackgroundJobName =
            _selectedBackgroundJobName ??
            preferredJob?.jobName ??
            (jobs.isNotEmpty ? jobs.first.jobName : null);
        _loadingBackgroundJobs = false;
      });
    } catch (_) {
      setState(() {
        _loadingBackgroundJobs = false;
        _backgroundJobMessage = 'تعذر تحميل عمليات تحديث المعرفة حاليًا.';
      });
    }
  }

  Future<void> _runSelectedBackgroundJob() async {
    final jobName = _selectedBackgroundJobName;
    if (jobName == null || _submittingBackgroundJob || !_canWritePolicy) {
      return;
    }

    setState(() {
      _submittingBackgroundJob = true;
      _backgroundJobMessage = null;
    });

    try {
      final options = <String, Object>{};
      if (_jobSupportsRefreshOption(jobName)) {
        options['refresh'] = _backgroundJobRefreshOption;
      }

      final response = await _client.post(
        Uri.parse('$apiBaseUrl/api/admin/jobs/run'),
        headers: {..._adminHeaders(), 'Content-Type': 'application/json'},
        body: jsonEncode({'job_name': jobName, 'options': options}),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _lastBackgroundJobStatus = BackgroundJobStatusModel.fromRunJson(
          payload,
        );
        _backgroundJobMessage = 'تم إرسال المهمة للخلفية بنجاح.';
      });
      await _loadObservabilitySummary();
    } catch (_) {
      setState(() {
        _backgroundJobMessage =
            'تعذر إرسال المهمة الآن. تأكد من تشغيل Redis وWorker.';
      });
    } finally {
      if (mounted) {
        setState(() {
          _submittingBackgroundJob = false;
        });
      }
    }
  }

  Future<void> _loadBackgroundJobStatus() async {
    final job = _lastBackgroundJobStatus;
    if (job == null || _refreshingBackgroundJobStatus) {
      return;
    }

    setState(() {
      _refreshingBackgroundJobStatus = true;
      _backgroundJobMessage = null;
    });

    try {
      final response = await _client.get(
        Uri.parse(
          '$apiBaseUrl/api/admin/jobs/${job.jobId}',
        ).replace(queryParameters: {'job_name': job.jobName}),
        headers: _adminHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _lastBackgroundJobStatus = BackgroundJobStatusModel.fromStatusJson(
          payload,
        );
      });
    } catch (_) {
      setState(() {
        _backgroundJobMessage = 'تعذر تحديث حالة المهمة الحالية.';
      });
    } finally {
      if (mounted) {
        setState(() {
          _refreshingBackgroundJobStatus = false;
        });
      }
    }
  }

  bool _jobSupportsRefreshOption(String jobName) {
    return jobName == 'fetch_raw_sources' || jobName == 'refresh_source_pack';
  }

  void _refreshAdminPanelsForProfile() {
    if (_canReadAudit) {
      _loadObservabilitySummary();
      _loadAuditEvents();
    } else {
      setState(() {
        _observabilitySummary = null;
        _loadingObservability = false;
        _auditEvents = const [];
        _loadingAuditEvents = false;
        _auditMessage = null;
        _selectedAuditDetail = null;
        _selectedAuditEventId = null;
        _comparisonAuditDetail = null;
        _comparisonAuditEventId = null;
        _loadingAuditDetail = false;
        _loadingComparisonAuditDetail = false;
        _auditDetailMessage = null;
        _auditCompareMessage = null;
      });
    }

    if (_canReadPolicy) {
      _loadPolicyAdminData();
      _loadBackgroundJobsCatalog();
    } else {
      setState(() {
        _policySummary = null;
        _policyVersions = const [];
        _policyDiffPreview = null;
        _selectedRollbackVersionId = null;
        _loadingPolicy = false;
        _policyMessage = null;
        _backgroundJobs = const [];
        _selectedBackgroundJobName = null;
        _lastBackgroundJobStatus = null;
        _loadingBackgroundJobs = false;
        _submittingBackgroundJob = false;
        _refreshingBackgroundJobStatus = false;
        _backgroundJobRefreshOption = false;
        _backgroundJobMessage = null;
      });
    }
  }

  void _switchProfile(AppIdentityProfile profile) {
    setState(() {
      _activeProfile = profile;
      _errorMessage = null;
      _policyMessage = null;
    });
    _refreshAdminPanelsForProfile();
  }

  void _useSuggestedQuestion(String question) {
    setState(() {
      _controller.text = question;
      _controller.selection = TextSelection.collapsed(offset: question.length);
    });
  }

  AppIdentityProfile _resolveInitialProfile() {
    final profile = Uri.base.queryParameters['profile'];
    if (profile == 'admin') {
      return _adminProfile;
    }
    return _businessProfile;
  }

  String _resolveInitialQuery() {
    final query = Uri.base.queryParameters['q']?.trim();
    if (query != null && query.isNotEmpty) {
      return query;
    }
    return 'كم عدد أيام الإجازة السنوية بعد خمس سنوات خدمة؟';
  }

  Future<void> _submitQuery() async {
    FocusScope.of(context).unfocus();
    if (_controller.text.trim().isEmpty) {
      setState(() {
        _errorMessage =
            'اكتب استفسارًا واضحًا عن نظام العمل حتى نبحث في النصوص العربية المناسبة.';
      });
      return;
    }

    setState(() {
      _submitting = true;
      _errorMessage = null;
    });

    try {
      final response = await _client.post(
        Uri.parse('$apiBaseUrl/api/rag/query'),
        headers: const {'Content-Type': 'application/json'},
        body: jsonEncode({
          'query': _controller.text.trim(),
          'tenant_id': _activeProfile.tenantId,
          'user_id': _activeProfile.userId,
          'roles': _activeProfile.roles,
          'permissions': _activeProfile.permissions,
          'project_id': _activeProfile.projectId,
          'source_scope': 'saudi_labor_law',
        }),
      );
      if (response.statusCode != 200) {
        throw Exception('status ${response.statusCode}');
      }
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        _response = RagResponse.fromJson(payload);
        _showAnswerDetail = false;
        _showTechDetails = false;
      });
      _refreshAdminPanelsForProfile();
    } catch (_) {
      setState(() {
        _errorMessage =
            'تعذر إرسال السؤال إلى الباكند. تأكد من تشغيل الخدمة ثم حاول مرة أخرى.';
      });
    } finally {
      if (mounted) {
        setState(() {
          _submitting = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: Stack(
        children: [
          const _BackgroundGlow(),
          SafeArea(
            child: LayoutBuilder(
              builder: (context, constraints) {
                final wide = constraints.maxWidth >= 1100;
                return SingleChildScrollView(
                  padding: EdgeInsets.symmetric(
                    horizontal: wide ? 48 : 20,
                    vertical: 24,
                  ),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 1380),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          _buildProductHeader(theme),
                          const SizedBox(height: 18),
                          AnimatedSlide(
                            duration: const Duration(milliseconds: 700),
                            curve: Curves.easeOutCubic,
                            offset: _screenReady
                                ? Offset.zero
                                : const Offset(0, .08),
                            child: AnimatedOpacity(
                              duration: const Duration(milliseconds: 650),
                              opacity: _screenReady ? 1 : 0,
                              child: wide
                                  ? Row(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Expanded(
                                          flex: 7,
                                          child: _buildHero(theme),
                                        ),
                                        const SizedBox(width: 20),
                                        Expanded(
                                          flex: 5,
                                          child: Column(
                                            children: [
                                              _buildReadinessRail(theme),
                                              if (_canReadAudit) ...[
                                                const SizedBox(height: 16),
                                                _buildObservabilityRail(theme),
                                              ],
                                              if (_canReadPolicy) ...[
                                                const SizedBox(height: 16),
                                                _buildPolicyRail(theme),
                                                const SizedBox(height: 16),
                                                _buildBackgroundJobsRail(theme),
                                              ],
                                            ],
                                          ),
                                        ),
                                      ],
                                    )
                                  : Column(
                                      children: [
                                        _buildHero(theme),
                                        const SizedBox(height: 16),
                                        _buildReadinessRail(theme),
                                        if (_canReadAudit) ...[
                                          const SizedBox(height: 16),
                                          _buildObservabilityRail(theme),
                                        ],
                                        if (_canReadPolicy) ...[
                                          const SizedBox(height: 16),
                                          _buildPolicyRail(theme),
                                          const SizedBox(height: 16),
                                          _buildBackgroundJobsRail(theme),
                                        ],
                                      ],
                                    ),
                            ),
                          ),
                          const SizedBox(height: 22),
                          AnimatedSlide(
                            duration: const Duration(milliseconds: 820),
                            curve: Curves.easeOutCubic,
                            offset: _screenReady
                                ? Offset.zero
                                : const Offset(0, .12),
                            child: AnimatedOpacity(
                              duration: const Duration(milliseconds: 760),
                              opacity: _screenReady ? 1 : 0,
                              child: wide
                                  ? Row(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Expanded(
                                          flex: 6,
                                          child: _buildComposer(theme),
                                        ),
                                        const SizedBox(width: 20),
                                        Expanded(
                                          flex: 6,
                                          child: _buildAnswerPanel(theme),
                                        ),
                                      ],
                                    )
                                  : Column(
                                      children: [
                                        _buildComposer(theme),
                                        const SizedBox(height: 20),
                                        _buildAnswerPanel(theme),
                                      ],
                                    ),
                            ),
                          ),
                          const SizedBox(height: 18),
                          _buildFooter(theme),
                        ],
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildProductHeader(ThemeData theme) {
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(26),
        color: Colors.white.withValues(alpha: .88),
        border: Border.all(color: const Color(0xFFE0EAE3)),
        boxShadow: const [
          BoxShadow(
            color: Color(0x1A0E6B52),
            blurRadius: 30,
            offset: Offset(0, 18),
          ),
        ],
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 18),
        child: LayoutBuilder(
          builder: (context, constraints) {
            final compact = constraints.maxWidth < 760;
            final brand = Row(
              children: [
                Flex(
                  direction: Axis.horizontal,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 46,
                      height: 46,
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(16),
                        gradient: const LinearGradient(
                          begin: Alignment.topRight,
                          end: Alignment.bottomLeft,
                          colors: [Color(0xFFFFE7AA), Color(0xFF0E6B52)],
                        ),
                        boxShadow: const [
                          BoxShadow(
                            color: Color(0x3317A97C),
                            blurRadius: 18,
                            offset: Offset(0, 10),
                          ),
                        ],
                      ),
                      child: const Icon(
                        Icons.account_balance_rounded,
                        color: Color(0xFF071421),
                      ),
                    ),
                  ],
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'منصة الامتثال لنظام العمل السعودي',
                        style: theme.textTheme.titleLarge?.copyWith(
                          fontSize: 18,
                        ),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                      Text(
                        'استعلامات موارد بشرية موثقة بالنصوص العربية وسجل مراجعة داخلي',
                        style: theme.textTheme.bodyMedium,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
              ],
            );
            const badges = Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                _TopBadge(
                  icon: Icons.public_rounded,
                  label: 'نصوص عربية رسمية',
                ),
                _TopBadge(icon: Icons.rule_rounded, label: 'صلاحيات حسب الدور'),
                _TopBadge(
                  icon: Icons.history_edu_rounded,
                  label: 'أثر مراجعة محفوظ',
                ),
              ],
            );

            if (compact) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [brand, const SizedBox(height: 14), badges],
              );
            }
            return Row(
              children: [
                Expanded(child: brand),
                const SizedBox(width: 18),
                Flexible(
                  child: Align(
                    alignment: AlignmentDirectional.centerEnd,
                    child: badges,
                  ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _buildHero(ThemeData theme) {
    final status = _sourceStatus;
    return _GlassPanel(
      padding: const EdgeInsets.all(28),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: const [
              _TopBadge(icon: Icons.gpp_good_rounded, label: 'استناد نظامي'),
              _TopBadge(
                icon: Icons.fact_check_rounded,
                label: 'إجابة قابلة للتحقق',
              ),
              _TopBadge(icon: Icons.receipt_long_rounded, label: 'سجل قرار'),
            ],
          ),
          const SizedBox(height: 24),
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              _ProfileChip(
                label: _businessProfile.label,
                selected: _activeProfile.key == _businessProfile.key,
                onTap: () => _switchProfile(_businessProfile),
              ),
              _ProfileChip(
                label: _adminProfile.label,
                selected: _activeProfile.key == _adminProfile.key,
                onTap: () => _switchProfile(_adminProfile),
              ),
            ],
          ),
          const SizedBox(height: 20),
          Text(
            'استعلامات نظام العمل بإجابات قابلة للاستناد',
            style: theme.textTheme.displayLarge?.copyWith(fontSize: 44),
          ),
          const SizedBox(height: 16),
          Text(
            'خدمة عربية تساعد فرق الموارد البشرية على فحص أسئلة الإجازات، نهاية الخدمة، وسياسات العمل عبر مصادر موثوقة مع توثيق سبب الإجابة ومسار المراجعة.',
            style: theme.textTheme.bodyLarge,
          ),
          const SizedBox(height: 14),
          Text(
            _canReadAudit
                ? 'وضع الامتثال مفعل: تظهر مؤشرات الخدمة، سجل القرارات، وإدارة السياسات للمراجعة الداخلية.'
                : 'وضع خدمة الموظف: يظهر مسار الاستفسار النظامي فقط، بينما تبقى أدوات الامتثال الإدارية مخفية.',
            style: theme.textTheme.bodyMedium?.copyWith(
              color: _canReadAudit
                  ? const Color(0xFF0E6B52)
                  : const Color(0xFF667972),
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 26),
          Wrap(
            spacing: 14,
            runSpacing: 14,
            children: [
              _MetricChip(
                title: 'نطاق المعرفة',
                value: status == null
                    ? '...'
                    : '${status.documentCount} مستندات',
              ),
              _MetricChip(
                title: 'طريقة البحث',
                value: _loadingStatus ? 'فحص...' : 'استرجاع موثق',
              ),
              _MetricChip(
                title: 'جاهزية الخدمة',
                value: _loadingStatus
                    ? 'جاري التحقق'
                    : (status?.indexed ?? false
                          ? 'جاهز للاستعلام'
                          : 'غير جاهز'),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildReadinessRail(ThemeData theme) {
    return _GlassPanel(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('جاهزية المعرفة النظامية', style: theme.textTheme.titleLarge),
          const SizedBox(height: 14),
          Text(
            'تحقق سريع من توفر النصوص العربية وفهرستها قبل استخدام الإجابات في سيناريو موارد بشرية فعلي.',
            style: theme.textTheme.bodyMedium,
          ),
          const SizedBox(height: 18),
          if (_loadingStatus)
            const LinearProgressIndicator(minHeight: 6)
          else
            Column(
              children: [
                _ReadinessRow(
                  icon: Icons.folder_open_rounded,
                  title: 'النصوص العربية',
                  subtitle: _sourceStatus?.sourcePackReady == true
                      ? 'مصادر نظام العمل محملة وجاهزة للبحث'
                      : 'مصادر المعرفة غير مكتملة',
                  ok: _sourceStatus?.sourcePackReady == true,
                ),
                _ReadinessRow(
                  icon: Icons.storage_rounded,
                  title: 'فهرس الاسترجاع',
                  subtitle: _sourceStatus?.indexed == true
                      ? 'جاهز لاسترجاع المواد ذات الصلة'
                      : 'الفهرس يحتاج إلى تحديث',
                  ok: _sourceStatus?.indexed == true,
                ),
                _ReadinessRow(
                  icon: Icons.verified_user_rounded,
                  title: 'ضوابط السلامة',
                  subtitle: 'حماية بيانات الموظفين ومنع التعليمات غير الملائمة',
                  ok: true,
                ),
              ],
            ),
        ],
      ),
    );
  }

  Widget _buildObservabilityRail(ThemeData theme) {
    final summary = _observabilitySummary;
    return _GlassPanel(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('مؤشرات الالتزام والتشغيل', style: theme.textTheme.titleLarge),
          const SizedBox(height: 14),
          Text(
            'قراءة مختصرة لنجاح الاستعلامات، قرارات الوصول، وأكثر نطاقات نظام العمل استخدامًا.',
            style: theme.textTheme.bodyMedium,
          ),
          const SizedBox(height: 18),
          if (_loadingObservability)
            const LinearProgressIndicator(minHeight: 6)
          else if (summary == null)
            const _StatusBanner(
              icon: Icons.analytics_outlined,
              color: Color(0xFFFFB380),
              message: 'تعذر تحميل مؤشرات التشغيل حاليًا.',
            )
          else ...[
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                _MetricChip(
                  title: 'إجمالي الأحداث',
                  value: '${summary.totalEvents}',
                ),
                _MetricChip(
                  title: 'متوسط الاستجابة',
                  value: '${summary.averageLatencyMs.toStringAsFixed(1)} ms',
                ),
                _MetricChip(
                  title: 'الحالات المرفوضة',
                  value: '${summary.deniedEvents}',
                ),
              ],
            ),
            const SizedBox(height: 18),
            _MetricListPanel(
              title: 'حالات التشغيل',
              items: summary.statusCounts,
              emptyLabel: 'لا توجد حالات بعد',
            ),
            const SizedBox(height: 12),
            _MetricListPanel(
              title: 'أكثر أسباب المنع',
              items: summary.accessReasonCounts,
              emptyLabel: 'لا توجد أسباب منع مسجلة',
            ),
            const SizedBox(height: 12),
            _MetricListPanel(
              title: 'أكثر النطاقات استخدامًا',
              items: summary.sourceScopeCounts,
              emptyLabel: 'لا توجد نطاقات بعد',
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: Text(
                    'آخر الاستعلامات المسجلة',
                    style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
                  ),
                ),
                TextButton.icon(
                  onPressed: _loadingAuditEvents ? null : _loadAuditEvents,
                  icon: const Icon(Icons.sync_rounded),
                  label: const Text('تحديث'),
                ),
              ],
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _auditSearchController,
              onSubmitted: (_) => _loadAuditEvents(),
              decoration: const InputDecoration(
                hintText: 'ابحث داخل نص السؤال',
                prefixIcon: Icon(Icons.search_rounded),
              ),
            ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                SizedBox(
                  width: 180,
                  child: DropdownButtonFormField<String>(
                    value: _auditStatusFilter,
                    items: const [
                      DropdownMenuItem<String>(
                        value: null,
                        child: Text('كل الحالات'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'ok',
                        child: Text('نجاح'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'blocked',
                        child: Text('محجوب'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'denied',
                        child: Text('مرفوض'),
                      ),
                    ],
                    onChanged: (value) {
                      setState(() {
                        _auditStatusFilter = value;
                      });
                      _loadAuditEvents();
                    },
                    decoration: const InputDecoration(hintText: 'الحالة'),
                  ),
                ),
                SizedBox(
                  width: 180,
                  child: DropdownButtonFormField<String>(
                    value: _auditDecisionFilter,
                    items: const [
                      DropdownMenuItem<String>(
                        value: null,
                        child: Text('كل القرارات'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'allowed',
                        child: Text('مسموح'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'blocked',
                        child: Text('محجوب'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'denied',
                        child: Text('مرفوض'),
                      ),
                    ],
                    onChanged: (value) {
                      setState(() {
                        _auditDecisionFilter = value;
                      });
                      _loadAuditEvents();
                    },
                    decoration: const InputDecoration(hintText: 'القرار'),
                  ),
                ),
                SizedBox(
                  width: 220,
                  child: DropdownButtonFormField<String>(
                    value: _auditSourceScopeFilter,
                    items: const [
                      DropdownMenuItem<String>(
                        value: null,
                        child: Text('كل النطاقات'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'saudi_labor_law',
                        child: Text('saudi_labor_law'),
                      ),
                      DropdownMenuItem<String>(
                        value: 'internal_hr_private',
                        child: Text('internal_hr_private'),
                      ),
                    ],
                    onChanged: (value) {
                      setState(() {
                        _auditSourceScopeFilter = value;
                      });
                      _loadAuditEvents();
                    },
                    decoration: const InputDecoration(hintText: 'النطاق'),
                  ),
                ),
                SizedBox(
                  width: 220,
                  child: DropdownButtonFormField<String>(
                    value: _auditActorUserFilter,
                    items: _auditActorFilterItems(),
                    onChanged: (value) {
                      setState(() {
                        _auditActorUserFilter = value;
                      });
                      _loadAuditEvents();
                    },
                    decoration: const InputDecoration(hintText: 'المستخدم'),
                  ),
                ),
                OutlinedButton.icon(
                  onPressed: _clearAuditFilters,
                  icon: const Icon(Icons.filter_alt_off_rounded),
                  label: const Text('إعادة التعيين'),
                ),
              ],
            ),
            const SizedBox(height: 10),
            if (_loadingAuditEvents)
              const LinearProgressIndicator(minHeight: 6)
            else if (_auditMessage != null)
              _StatusBanner(
                icon: Icons.history_toggle_off_rounded,
                color: const Color(0xFFFFB380),
                message: _auditMessage!,
              )
            else if (_auditEvents.isEmpty)
              const _StatusBanner(
                icon: Icons.history_rounded,
                color: Color(0xFF8AA8C7),
                message: 'لا توجد استعلامات مسجلة للعرض بعد.',
              )
            else
              Column(
                children: _auditEvents
                    .map(
                      (event) => Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: _AuditEventCard(
                          event: event,
                          highlighted:
                              _selectedAuditEventId == event.auditEventId ||
                              _response?.auditEventId == event.auditEventId,
                          downloading:
                              _downloadingAuditEventId == event.auditEventId,
                          onSelect: () =>
                              _loadAuditEventDetail(event.auditEventId),
                          onDownload: _exportingAuditBundle
                              ? null
                              : () => _downloadAuditExportBundleById(
                                  event.auditEventId,
                                ),
                        ),
                      ),
                    )
                    .toList(),
              ),
            const SizedBox(height: 14),
            _buildAuditDetailPanel(theme),
          ],
        ],
      ),
    );
  }

  Widget _buildPolicyRail(ThemeData theme) {
    final summary = _policySummary;
    final selectedVersionId = _selectedRollbackVersionId;
    final latestVersion = _policyVersions.isNotEmpty
        ? _policyVersions.first
        : null;

    return _GlassPanel(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('ضبط الصلاحيات والسياسات', style: theme.textTheme.titleLarge),
          const SizedBox(height: 14),
          Text(
            'إدارة نسخ سياسة الوصول ومعاينة أثر التغيير قبل الاسترجاع، لضمان أن كل قرار امتثال قابل للتفسير.',
            style: theme.textTheme.bodyMedium,
          ),
          const SizedBox(height: 18),
          if (_loadingPolicy)
            const LinearProgressIndicator(minHeight: 6)
          else ...[
            if (_policyMessage != null) ...[
              _StatusBanner(
                icon: Icons.policy_outlined,
                color: const Color(0xFFFFB380),
                message: _policyMessage!,
              ),
              const SizedBox(height: 14),
            ],
            if (summary != null) ...[
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  _MetricChip(title: 'نسخة السياسة', value: summary.version),
                  _MetricChip(
                    title: 'عدد الجهات',
                    value: '${summary.tenantCount}',
                  ),
                  _MetricChip(
                    title: 'عدد المشاريع',
                    value: '${summary.projectCount}',
                  ),
                ],
              ),
              const SizedBox(height: 18),
            ],
            _MetricListPanel(
              title: 'آخر النسخ',
              items: _policyVersions
                  .take(3)
                  .map(
                    (item) => MetricCountModel(
                      key:
                          'v${item.policyVersion} • ${item.actorUserId ?? 'admin'}',
                      count: 1,
                    ),
                  )
                  .toList(),
              emptyLabel: 'لا توجد نسخ محفوظة بعد.',
            ),
            if (_policyVersions.length > 1) ...[
              const SizedBox(height: 16),
              DropdownButtonFormField<String>(
                value: selectedVersionId,
                items: _policyVersions
                    .skip(1)
                    .map(
                      (version) => DropdownMenuItem<String>(
                        value: version.versionId,
                        child: Text(
                          'استرجاع ${version.policyVersion} (${version.createdAt.split("T").first})',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    )
                    .toList(),
                onChanged: (value) {
                  if (value == null) {
                    return;
                  }
                  setState(() {
                    _selectedRollbackVersionId = value;
                  });
                  _loadPolicyDiffPreview(value);
                },
                decoration: const InputDecoration(
                  hintText: 'اختر نسخة سابقة للمقارنة أو الاسترجاع',
                ),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: _loadingPolicy ? null : _loadPolicyAdminData,
                      icon: const Icon(Icons.sync_rounded),
                      label: const Text('تحديث السياسات'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: _submittingRollback
                          ? null
                          : _rollbackSelectedPolicyVersion,
                      icon: _submittingRollback
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.restore_rounded),
                      label: Text(
                        _submittingRollback
                            ? 'جاري الاسترجاع...'
                            : 'استرجاع النسخة',
                      ),
                      style: FilledButton.styleFrom(
                        backgroundColor: const Color(0xFF0E6B52),
                        foregroundColor: Colors.white,
                      ),
                    ),
                  ),
                ],
              ),
            ],
            if (_policyDiffPreview != null && latestVersion != null) ...[
              const SizedBox(height: 18),
              Text(
                'معاينة الفرق',
                style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
              ),
              const SizedBox(height: 10),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: const Color(0xFFF7FAF7),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: const Color(0xFFE2E9E5)),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${_policyDiffPreview!.fromPolicyVersion} ← ${_policyDiffPreview!.toPolicyVersion}',
                        style: theme.textTheme.bodyLarge?.copyWith(
                          color: const Color(0xFF14221D),
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 10),
                      ..._policyDiffPreview!.diffLines
                          .take(8)
                          .map(
                            (line) => Padding(
                              padding: const EdgeInsets.only(bottom: 6),
                              child: Text(
                                line,
                                style: theme.textTheme.bodyMedium?.copyWith(
                                  color: line.startsWith('+')
                                      ? const Color(0xFF8AF7D0)
                                      : line.startsWith('-')
                                      ? const Color(0xFFFFA6A6)
                                      : const Color(0xFFB8C7DA),
                                  fontFamily: 'monospace',
                                ),
                              ),
                            ),
                          ),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ],
      ),
    );
  }

  Widget _buildBackgroundJobsRail(ThemeData theme) {
    final selectedJob = _backgroundJobs
        .where((job) => job.jobName == _selectedBackgroundJobName)
        .cast<BackgroundJobCatalogItemModel?>()
        .firstWhere((job) => job != null, orElse: () => null);
    final lastStatus = _lastBackgroundJobStatus;
    final supportsRefresh =
        _selectedBackgroundJobName != null &&
        _jobSupportsRefreshOption(_selectedBackgroundJobName!);

    return _GlassPanel(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'تحديث مصادر المعرفة',
                  style: theme.textTheme.titleLarge,
                ),
              ),
              const _TinyPill(label: 'تشغيل مراقب'),
            ],
          ),
          const SizedBox(height: 14),
          Text(
            'تشغيل منظم لتحديث النصوص العربية وإعادة بناء الفهرس، مع متابعة الحالة دون تعريض تفاصيل البنية للمستخدم النهائي.',
            style: theme.textTheme.bodyMedium,
          ),
          const SizedBox(height: 18),
          if (_loadingBackgroundJobs)
            const LinearProgressIndicator(minHeight: 6)
          else ...[
            if (_backgroundJobMessage != null) ...[
              _StatusBanner(
                icon: Icons.work_history_rounded,
                color: const Color(0xFFFFB380),
                message: _backgroundJobMessage!,
              ),
              const SizedBox(height: 14),
            ],
            if (_backgroundJobs.isEmpty)
              const _StatusBanner(
                icon: Icons.inventory_2_outlined,
                color: Color(0xFF8AA8C7),
                message: 'لا توجد مهام خلفية معرفة حاليًا.',
              )
            else ...[
              DropdownButtonFormField<String>(
                value: _selectedBackgroundJobName,
                items: _backgroundJobs
                    .map(
                      (job) => DropdownMenuItem<String>(
                        value: job.jobName,
                        child: Text(
                          job.arabicLabel,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    )
                    .toList(),
                onChanged: _submittingBackgroundJob
                    ? null
                    : (value) {
                        if (value == null) {
                          return;
                        }
                        setState(() {
                          _selectedBackgroundJobName = value;
                          if (!_jobSupportsRefreshOption(value)) {
                            _backgroundJobRefreshOption = false;
                          }
                        });
                      },
                decoration: const InputDecoration(
                  hintText: 'اختر عملية بيانات',
                ),
              ),
              if (selectedJob != null) ...[
                const SizedBox(height: 10),
                Text(
                  selectedJob.arabicDescription,
                  style: theme.textTheme.bodyMedium,
                ),
              ],
              if (supportsRefresh) ...[
                const SizedBox(height: 10),
                SwitchListTile(
                  value: _backgroundJobRefreshOption,
                  onChanged: _submittingBackgroundJob
                      ? null
                      : (value) {
                          setState(() {
                            _backgroundJobRefreshOption = value;
                          });
                        },
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  activeColor: const Color(0xFF17C392),
                  title: const Text('تحديث كامل من المصدر الرسمي'),
                  subtitle: const Text(
                    'استخدمها عندما تريد إعادة تنزيل النسخ العربية الرسمية بدل الاعتماد على الملفات الحالية.',
                  ),
                ),
              ],
              const SizedBox(height: 14),
              Row(
                children: [
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: !_canWritePolicy || _submittingBackgroundJob
                          ? null
                          : _runSelectedBackgroundJob,
                      icon: _submittingBackgroundJob
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.play_arrow_rounded),
                      label: Text(
                        _submittingBackgroundJob
                            ? 'جاري الإرسال...'
                            : 'بدء العملية',
                      ),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed:
                          lastStatus == null || _refreshingBackgroundJobStatus
                          ? null
                          : _loadBackgroundJobStatus,
                      icon: _refreshingBackgroundJobStatus
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.refresh_rounded),
                      label: const Text('تحديث الحالة'),
                    ),
                  ),
                ],
              ),
              if (lastStatus != null) ...[
                const SizedBox(height: 16),
                DecoratedBox(
                  decoration: BoxDecoration(
                    color: const Color(0xFFF7FAF7),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: const Color(0xFFE2E9E5)),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                'آخر مهمة مرسلة',
                                style: theme.textTheme.bodyLarge?.copyWith(
                                  color: const Color(0xFF14221D),
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                            _TinyStatusChip(
                              label: lastStatus.statusLabel,
                              ok:
                                  lastStatus.successful == true ||
                                  lastStatus.status == 'SUCCESS',
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 10,
                          runSpacing: 10,
                          children: [
                            _InfoTag(label: 'Job', value: lastStatus.jobName),
                            _InfoTag(label: 'ID', value: lastStatus.jobId),
                            _InfoTag(
                              label: 'Ready',
                              value: lastStatus.ready ? 'نعم' : 'لا',
                            ),
                          ],
                        ),
                        if (lastStatus.resultPreview != null) ...[
                          const SizedBox(height: 10),
                          Text(
                            lastStatus.resultPreview!,
                            maxLines: 3,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              color: const Color(0xFF526761),
                            ),
                          ),
                        ],
                        if (lastStatus.error != null) ...[
                          const SizedBox(height: 10),
                          Text(
                            lastStatus.error!,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              color: const Color(0xFFFFA6A6),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ],
        ],
      ),
    );
  }

  Widget _buildAuditDetailPanel(ThemeData theme) {
    final detail = _selectedAuditDetail;
    if (_loadingAuditDetail) {
      return const LinearProgressIndicator(minHeight: 6);
    }
    if (_auditDetailMessage != null) {
      return _StatusBanner(
        icon: Icons.find_in_page_outlined,
        color: const Color(0xFFFFB380),
        message: _auditDetailMessage!,
      );
    }
    if (detail == null) {
      return const _StatusBanner(
        icon: Icons.rule_folder_outlined,
        color: Color(0xFF8AA8C7),
        message: 'اختر حدثًا من السجل لعرض تفاصيله التشغيلية والتفسيرية.',
      );
    }

    final comparisonCandidates = _auditEvents
        .where((event) => event.auditEventId != detail.auditEventId)
        .toList();
    final metadata = detail.metadata;
    final confidence = AnswerConfidence.fromMetadata(metadata);
    final provenance = AnswerProvenance.fromMetadata(metadata);
    final diagnostics = RetrievalDiagnostic.listFromMetadata(metadata);
    final timeline = QueryTraceStep.listFromMetadata(metadata);
    final primaryChunkId = metadata['primary_citation_chunk_id'] as String?;
    final primaryCitation = detail.answerSnapshot.citations
        .cast<CitationModel?>()
        .firstWhere(
          (citation) => citation?.chunkId == primaryChunkId,
          orElse: () => detail.answerSnapshot.citations.isEmpty
              ? null
              : detail.answerSnapshot.citations.first,
        );
    final supportingCitations = detail.answerSnapshot.citations
        .where((citation) => citation.chunkId != primaryCitation?.chunkId)
        .toList();

    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: const Color(0xFFE2E9E5)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'تفاصيل الحدث المختار',
              style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
            ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                _InfoTag(label: 'Audit ID', value: detail.auditEventId),
                _InfoTag(label: 'الحالة', value: detail.statusLabel),
                _InfoTag(label: 'القرار', value: detail.accessDecisionLabel),
              ],
            ),
            if (comparisonCandidates.isNotEmpty) ...[
              const SizedBox(height: 14),
              DropdownButtonFormField<String>(
                value: _comparisonAuditEventId,
                items: comparisonCandidates
                    .map(
                      (event) => DropdownMenuItem<String>(
                        value: event.auditEventId,
                        child: Text(
                          event.queryText,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    )
                    .toList(),
                onChanged: (value) {
                  if (value == null || value.isEmpty) {
                    return;
                  }
                  _loadComparisonAuditEventDetail(value);
                },
                decoration: const InputDecoration(
                  hintText: 'اختر حدثًا ثانيًا للمقارنة',
                ),
              ),
            ],
            if (_loadingComparisonAuditDetail) ...[
              const SizedBox(height: 12),
              const LinearProgressIndicator(minHeight: 6),
            ] else if (_auditCompareMessage != null) ...[
              const SizedBox(height: 12),
              _StatusBanner(
                icon: Icons.compare_arrows_rounded,
                color: const Color(0xFFFFB380),
                message: _auditCompareMessage!,
              ),
            ] else if (_comparisonAuditDetail != null) ...[
              const SizedBox(height: 14),
              _AuditComparisonPanel(
                primary: detail,
                secondary: _comparisonAuditDetail!,
              ),
            ],
            if (detail.answerSnapshot.answerBrief?.trim().isNotEmpty ==
                true) ...[
              const SizedBox(height: 14),
              Text(
                detail.answerSnapshot.answerBrief!,
                style: theme.textTheme.bodyLarge?.copyWith(
                  color: const Color(0xFF14221D),
                ),
              ),
            ],
            const SizedBox(height: 16),
            _AnswerConfidencePanel(confidence: confidence),
            const SizedBox(height: 12),
            _AnswerProvenancePanel(provenance: provenance),
            if (primaryCitation != null) ...[
              const SizedBox(height: 14),
              _PrimaryCitationPanel(citation: primaryCitation),
            ],
            if (supportingCitations.isNotEmpty) ...[
              const SizedBox(height: 12),
              ...supportingCitations
                  .take(2)
                  .map(
                    (citation) => Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: _CitationCard(citation: citation),
                    ),
                  ),
            ],
            if (timeline.isNotEmpty) ...[
              const SizedBox(height: 14),
              _QueryTraceTimelinePanel(steps: timeline),
            ],
            if (diagnostics.isNotEmpty) ...[
              const SizedBox(height: 14),
              _RetrievalDiagnosticsPanel(diagnostics: diagnostics),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildComposer(ThemeData theme) {
    return _GlassPanel(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('اكتب استفسارًا نظاميًا', style: theme.textTheme.titleLarge),
          const SizedBox(height: 12),
          Text(
            'اكتب سؤالًا كما يرد لمسؤول الموارد البشرية، وستظهر إجابة مختصرة مدعومة بالمصدر العربي ومعرّف المراجعة.',
            style: theme.textTheme.bodyMedium,
          ),
          const SizedBox(height: 18),
          TextField(
            controller: _controller,
            maxLines: 6,
            minLines: 5,
            textInputAction: TextInputAction.newline,
            decoration: const InputDecoration(
              hintText: 'مثال: ما هي مكافأة نهاية الخدمة بعد خمس سنوات؟',
            ),
          ),
          const SizedBox(height: 18),
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              FilledButton.icon(
                onPressed: _submitting ? null : _submitQuery,
                icon: _submitting
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.travel_explore_rounded),
                label: Text(
                  _submitting ? 'جارٍ فحص النصوص...' : 'تحليل الاستفسار',
                ),
                style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFF0E6B52),
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(
                    horizontal: 22,
                    vertical: 18,
                  ),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(18),
                  ),
                ),
              ),
              OutlinedButton.icon(
                onPressed: _loadingStatus ? null : _loadSourceStatus,
                icon: const Icon(Icons.sync_rounded),
                label: const Text('تحديث الجاهزية'),
              ),
            ],
          ),
          if (_errorMessage != null) ...[
            const SizedBox(height: 18),
            _StatusBanner(
              icon: Icons.error_outline_rounded,
              color: const Color(0xFFFF7D7D),
              message: _errorMessage!,
            ),
          ],
          const SizedBox(height: 18),
          const Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              _HintPill(label: 'نص عربي رسمي'),
              _HintPill(label: 'استناد نظامي'),
              _HintPill(label: 'سجل مراجعة'),
              _HintPill(label: 'خصوصية الموظف'),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildAnswerPanel(ThemeData theme) {
    final response = _response;
    final answerConfidence = response == null
        ? null
        : AnswerConfidence.fromMetadata(response.retrievalMetadata);
    final provenance = response == null
        ? null
        : AnswerProvenance.fromMetadata(response.retrievalMetadata);
    final retrievalDiagnostics = response == null
        ? const <RetrievalDiagnostic>[]
        : RetrievalDiagnostic.listFromMetadata(response.retrievalMetadata);
    final queryTraceTimeline = response == null
        ? const <QueryTraceStep>[]
        : QueryTraceStep.listFromMetadata(response.retrievalMetadata);
    final primaryCitationChunkId =
        response?.retrievalMetadata['primary_citation_chunk_id'] as String?;
    final primaryCitation = response == null
        ? null
        : response.citations.cast<CitationModel?>().firstWhere(
            (citation) => citation?.chunkId == primaryCitationChunkId,
            orElse: () =>
                response.citations.isEmpty ? null : response.citations.first,
          );
    final supportingCitations = response == null
        ? const <CitationModel>[]
        : response.citations
              .where((citation) => citation.chunkId != primaryCitation?.chunkId)
              .toList();
    final guidanceResponse = response?.isGuidanceResponse ?? false;
    return _GlassPanel(
      padding: const EdgeInsets.all(24),
      child: AnimatedSwitcher(
        duration: const Duration(milliseconds: 350),
        switchInCurve: Curves.easeOutCubic,
        switchOutCurve: Curves.easeInCubic,
        child: response == null
            ? SizedBox(
                key: const ValueKey('empty'),
                height: 420,
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Container(
                      width: 84,
                      height: 84,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        gradient: const LinearGradient(
                          colors: [Color(0xFFE8D7AE), Color(0xFF0E6B52)],
                        ),
                        boxShadow: const [
                          BoxShadow(
                            color: Color(0x6617C392),
                            blurRadius: 28,
                            spreadRadius: 2,
                          ),
                        ],
                      ),
                      child: const Icon(
                        Icons.manage_search_rounded,
                        color: Color(0xFF071421),
                        size: 40,
                      ),
                    ),
                    const SizedBox(height: 20),
                    Text(
                      'ستظهر الإجابة النظامية هنا',
                      style: theme.textTheme.headlineMedium,
                    ),
                    const SizedBox(height: 12),
                    Text(
                      'بعد تحليل الاستفسار ستظهر الخلاصة، المادة الداعمة، مستوى الثقة، ومسار المراجعة الداخلي.',
                      style: theme.textTheme.bodyMedium,
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              )
            : Column(
                key: const ValueKey('answer'),
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (guidanceResponse) ...[
                    _GuidanceResultPanel(
                      response: response,
                      onSuggestionSelected: _useSuggestedQuestion,
                    ),
                    if (queryTraceTimeline.isNotEmpty) ...[
                      const SizedBox(height: 18),
                      InkWell(
                        borderRadius: BorderRadius.circular(16),
                        onTap: () {
                          setState(() {
                            _showTechDetails = !_showTechDetails;
                          });
                        },
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                'مسار القرار المختصر',
                                style: theme.textTheme.titleLarge?.copyWith(
                                  fontSize: 18,
                                ),
                              ),
                            ),
                            AnimatedRotation(
                              turns: _showTechDetails ? 0.5 : 0,
                              duration: const Duration(milliseconds: 220),
                              child: const Icon(
                                Icons.expand_more_rounded,
                                color: Color(0xFF0E6B52),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                      AnimatedCrossFade(
                        duration: const Duration(milliseconds: 260),
                        firstChild: const SizedBox.shrink(),
                        secondChild: _QueryTraceTimelinePanel(
                          steps: queryTraceTimeline,
                        ),
                        crossFadeState: _showTechDetails
                            ? CrossFadeState.showSecond
                            : CrossFadeState.showFirst,
                      ),
                    ],
                  ] else ...[
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            'الإجابة الموثقة',
                            style: theme.textTheme.titleLarge,
                          ),
                        ),
                        _TinyStatusChip(
                          label: response.status == 'ok'
                              ? 'نجاح'
                              : response.status,
                          ok: response.status == 'ok',
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                    AnimatedContainer(
                      duration: const Duration(milliseconds: 420),
                      padding: const EdgeInsets.all(18),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF7FAF7),
                        borderRadius: BorderRadius.circular(22),
                        border: Border.all(color: const Color(0xFFE2E9E5)),
                      ),
                      child: Text(
                        response.answerBrief.isNotEmpty
                            ? response.answerBrief
                            : response.answer,
                        style: theme.textTheme.bodyLarge?.copyWith(
                          color: const Color(0xFF14221D),
                          fontSize: 18,
                        ),
                      ),
                    ),
                    if (answerConfidence != null) ...[
                      const SizedBox(height: 16),
                      _AnswerConfidencePanel(confidence: answerConfidence),
                    ],
                    if (provenance != null) ...[
                      const SizedBox(height: 16),
                      _AnswerProvenancePanel(provenance: provenance),
                    ],
                    if (primaryCitation != null) ...[
                      const SizedBox(height: 18),
                      Text(
                        'الاستناد النظامي',
                        style: theme.textTheme.titleLarge?.copyWith(
                          fontSize: 18,
                        ),
                      ),
                      const SizedBox(height: 10),
                      _PrimaryCitationPanel(citation: primaryCitation),
                    ],
                    if (response.answerDetail != null &&
                        response.answerDetail!.trim().isNotEmpty) ...[
                      const SizedBox(height: 16),
                      InkWell(
                        borderRadius: BorderRadius.circular(16),
                        onTap: () {
                          setState(() {
                            _showAnswerDetail = !_showAnswerDetail;
                          });
                        },
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                'تفصيل إضافي',
                                style: theme.textTheme.titleLarge?.copyWith(
                                  fontSize: 18,
                                ),
                              ),
                            ),
                            AnimatedRotation(
                              turns: _showAnswerDetail ? 0.5 : 0,
                              duration: const Duration(milliseconds: 220),
                              child: const Icon(
                                Icons.expand_more_rounded,
                                color: Color(0xFF0E6B52),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 10),
                      AnimatedCrossFade(
                        duration: const Duration(milliseconds: 260),
                        firstChild: const SizedBox.shrink(),
                        secondChild: AnimatedContainer(
                          duration: const Duration(milliseconds: 420),
                          padding: const EdgeInsets.all(18),
                          decoration: BoxDecoration(
                            color: const Color(0xFFF7FAF7),
                            borderRadius: BorderRadius.circular(20),
                            border: Border.all(color: const Color(0xFFE2E9E5)),
                          ),
                          child: Text(
                            response.answerDetail!,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              color: const Color(0xFF31433D),
                              height: 1.8,
                            ),
                          ),
                        ),
                        crossFadeState: _showAnswerDetail
                            ? CrossFadeState.showSecond
                            : CrossFadeState.showFirst,
                      ),
                    ],
                    const SizedBox(height: 18),
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            supportingCitations.isEmpty
                                ? 'المصدر'
                                : 'المراجع الداعمة',
                            style: theme.textTheme.titleLarge?.copyWith(
                              fontSize: 20,
                            ),
                          ),
                        ),
                        if (supportingCitations.isNotEmpty)
                          Text(
                            '${supportingCitations.length} مصدر',
                            style: theme.textTheme.bodyMedium?.copyWith(
                              color: const Color(0xFF0E6B52),
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    if (supportingCitations.isEmpty && primaryCitation != null)
                      _CitationCard(
                        citation: primaryCitation,
                        emphasisLabel: 'المصدر الأساسي',
                        highlighted: true,
                      )
                    else
                      ...supportingCitations.asMap().entries.map(
                        (entry) => Padding(
                          padding: const EdgeInsets.only(bottom: 12),
                          child: _CitationCard(
                            citation: entry.value,
                            emphasisLabel: entry.key == 0
                                ? 'دعم مباشر'
                                : 'مرجع إضافي',
                          ),
                        ),
                      ),
                    const SizedBox(height: 6),
                    InkWell(
                      borderRadius: BorderRadius.circular(16),
                      onTap: () {
                        setState(() {
                          _showTechDetails = !_showTechDetails;
                        });
                      },
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              'مسار المراجعة المختصر',
                              style: theme.textTheme.titleLarge?.copyWith(
                                fontSize: 18,
                              ),
                            ),
                          ),
                          AnimatedRotation(
                            turns: _showTechDetails ? 0.5 : 0,
                            duration: const Duration(milliseconds: 220),
                            child: const Icon(
                              Icons.expand_more_rounded,
                              color: Color(0xFF0E6B52),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                    AnimatedCrossFade(
                      duration: const Duration(milliseconds: 260),
                      firstChild: const SizedBox.shrink(),
                      secondChild: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (_canReadAudit &&
                              response.auditEventId.isNotEmpty) ...[
                            Align(
                              alignment: AlignmentDirectional.centerStart,
                              child: OutlinedButton.icon(
                                onPressed: _exportingAuditBundle
                                    ? null
                                    : _downloadAuditExportBundle,
                                icon: _exportingAuditBundle
                                    ? const SizedBox(
                                        width: 16,
                                        height: 16,
                                        child: CircularProgressIndicator(
                                          strokeWidth: 2,
                                        ),
                                      )
                                    : const Icon(Icons.download_rounded),
                                label: Text(
                                  _exportingAuditBundle
                                      ? 'جارٍ تجهيز الحزمة...'
                                      : 'تنزيل ملف المراجعة',
                                ),
                              ),
                            ),
                            const SizedBox(height: 14),
                          ],
                          Wrap(
                            spacing: 10,
                            runSpacing: 10,
                            children: [
                              _InfoTag(
                                label: 'معرّف المراجعة',
                                value: response.auditEventId,
                              ),
                              _InfoTag(
                                label: 'مزود الإجابة',
                                value:
                                    '${response.retrievalMetadata['provider']}',
                              ),
                              _InfoTag(
                                label: 'المقاطع المسترجعة',
                                value:
                                    '${response.retrievalMetadata['retrieved_count']} مقاطع',
                              ),
                            ],
                          ),
                          if (queryTraceTimeline.isNotEmpty) ...[
                            const SizedBox(height: 16),
                            _QueryTraceTimelinePanel(steps: queryTraceTimeline),
                          ],
                          if (_canReadAudit &&
                              retrievalDiagnostics.isNotEmpty) ...[
                            const SizedBox(height: 16),
                            _RetrievalDiagnosticsPanel(
                              diagnostics: retrievalDiagnostics,
                            ),
                          ],
                        ],
                      ),
                      crossFadeState: _showTechDetails
                          ? CrossFadeState.showSecond
                          : CrossFadeState.showFirst,
                    ),
                  ],
                ],
              ),
      ),
    );
  }

  Widget _buildFooter(ThemeData theme) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Text(
        'المخرجات تدعم قرارات الموارد البشرية والامتثال الداخلي، ولا تُعد بديلًا عن المراجعة القانونية المتخصصة.',
        style: theme.textTheme.bodyMedium?.copyWith(
          color: const Color(0xFF667972),
        ),
        textAlign: TextAlign.center,
      ),
    );
  }
}

class SourceStatus {
  SourceStatus({
    required this.sourcePackReady,
    required this.documentCount,
    required this.chunkCount,
    required this.indexed,
  });

  final bool sourcePackReady;
  final int documentCount;
  final int chunkCount;
  final bool indexed;

  factory SourceStatus.fromJson(Map<String, dynamic> json) {
    return SourceStatus(
      sourcePackReady: json['source_pack_ready'] as bool? ?? false,
      documentCount: json['document_count'] as int? ?? 0,
      chunkCount: json['chunk_count'] as int? ?? 0,
      indexed: json['indexed'] as bool? ?? false,
    );
  }
}

class ObservabilitySummary {
  ObservabilitySummary({
    required this.totalEvents,
    required this.averageLatencyMs,
    required this.deniedEvents,
    required this.blockedEvents,
    required this.policyChangeEvents,
    required this.statusCounts,
    required this.providerCounts,
    required this.accessReasonCounts,
    required this.sourceScopeCounts,
    required this.tenantCounts,
    required this.projectCounts,
  });

  final int totalEvents;
  final double averageLatencyMs;
  final int deniedEvents;
  final int blockedEvents;
  final int policyChangeEvents;
  final List<MetricCountModel> statusCounts;
  final List<MetricCountModel> providerCounts;
  final List<MetricCountModel> accessReasonCounts;
  final List<MetricCountModel> sourceScopeCounts;
  final List<MetricCountModel> tenantCounts;
  final List<MetricCountModel> projectCounts;

  factory ObservabilitySummary.fromJson(Map<String, dynamic> json) {
    List<MetricCountModel> parseList(String key) {
      final raw = json[key] as List<dynamic>? ?? const [];
      return raw
          .map(
            (item) => MetricCountModel.fromJson(item as Map<String, dynamic>),
          )
          .toList();
    }

    return ObservabilitySummary(
      totalEvents: json['total_events'] as int? ?? 0,
      averageLatencyMs: (json['average_latency_ms'] as num?)?.toDouble() ?? 0,
      deniedEvents: json['denied_events'] as int? ?? 0,
      blockedEvents: json['blocked_events'] as int? ?? 0,
      policyChangeEvents: json['policy_change_events'] as int? ?? 0,
      statusCounts: parseList('status_counts'),
      providerCounts: parseList('provider_counts'),
      accessReasonCounts: parseList('access_reason_counts'),
      sourceScopeCounts: parseList('source_scope_counts'),
      tenantCounts: parseList('tenant_counts'),
      projectCounts: parseList('project_counts'),
    );
  }
}

class PolicySummary {
  PolicySummary({
    required this.version,
    required this.tenantCount,
    required this.projectCount,
    required this.sourceScopeCount,
  });

  final String version;
  final int tenantCount;
  final int projectCount;
  final int sourceScopeCount;

  factory PolicySummary.fromJson(Map<String, dynamic> json) {
    return PolicySummary(
      version: json['version'] as String? ?? 'unknown',
      tenantCount: json['tenant_count'] as int? ?? 0,
      projectCount: json['project_count'] as int? ?? 0,
      sourceScopeCount: json['source_scope_count'] as int? ?? 0,
    );
  }
}

class PolicyVersionModel {
  PolicyVersionModel({
    required this.versionId,
    required this.policyVersion,
    required this.createdAt,
    required this.actorUserId,
    required this.changeComment,
  });

  final String versionId;
  final String policyVersion;
  final String createdAt;
  final String? actorUserId;
  final String? changeComment;

  factory PolicyVersionModel.fromJson(Map<String, dynamic> json) {
    return PolicyVersionModel(
      versionId: json['version_id'] as String? ?? '',
      policyVersion: json['policy_version'] as String? ?? 'unknown',
      createdAt: json['created_at'] as String? ?? '',
      actorUserId: json['actor_user_id'] as String?,
      changeComment: json['change_comment'] as String?,
    );
  }
}

class PolicyDiffPreview {
  PolicyDiffPreview({
    required this.fromPolicyVersion,
    required this.toPolicyVersion,
    required this.diffLines,
  });

  final String fromPolicyVersion;
  final String toPolicyVersion;
  final List<String> diffLines;

  factory PolicyDiffPreview.fromJson(Map<String, dynamic> json) {
    final lines = json['diff_lines'] as List<dynamic>? ?? const [];
    return PolicyDiffPreview(
      fromPolicyVersion: json['from_policy_version'] as String? ?? 'unknown',
      toPolicyVersion: json['to_policy_version'] as String? ?? 'unknown',
      diffLines: lines.map((item) => item as String).toList(),
    );
  }
}

class BackgroundJobCatalogItemModel {
  BackgroundJobCatalogItemModel({
    required this.jobName,
    required this.description,
    required this.queue,
  });

  final String jobName;
  final String description;
  final String queue;

  factory BackgroundJobCatalogItemModel.fromJson(Map<String, dynamic> json) {
    return BackgroundJobCatalogItemModel(
      jobName: json['job_name'] as String? ?? '',
      description: json['description'] as String? ?? '',
      queue: json['queue'] as String? ?? 'celery',
    );
  }

  String get arabicLabel {
    switch (jobName) {
      case 'fetch_raw_sources':
        return 'تنزيل النصوص الرسمية';
      case 'extract_raw_sources':
        return 'استخراج النصوص العربية';
      case 'build_source_pack':
        return 'تجهيز قاعدة المعرفة';
      case 'eval_rag_demo':
        return 'اختبار جودة الاسترجاع';
      case 'refresh_source_pack':
        return 'تحديث المعرفة النظامية';
      default:
        return jobName;
    }
  }

  String get arabicDescription {
    switch (jobName) {
      case 'fetch_raw_sources':
        return 'يجلب النسخ العربية الرسمية من مواقعها الأصلية ويحفظها كمواد أولية قابلة للمراجعة.';
      case 'extract_raw_sources':
        return 'يحوّل الملفات الخام إلى مقتطفات عربية مركزة تصلح للبحث والاسترجاع.';
      case 'build_source_pack':
        return 'يعيد تنظيم النصوص إلى مقاطع قابلة للاسترجاع في الإجابات النظامية.';
      case 'eval_rag_demo':
        return 'يشغل فحصًا سريعًا للتأكد أن الاسترجاع والإجابات تعمل كما نتوقع.';
      case 'refresh_source_pack':
        return 'ينفذ دورة تحديث المعرفة كاملة: جلب النصوص العربية، استخراجها، ثم تجهيزها للاسترجاع.';
      default:
        return description.isNotEmpty
            ? description
            : 'عملية تشغيلية مسجلة ضمن إدارة المعرفة.';
    }
  }
}

class BackgroundJobStatusModel {
  BackgroundJobStatusModel({
    required this.jobId,
    required this.jobName,
    required this.status,
    required this.ready,
    required this.successful,
    required this.result,
    required this.error,
  });

  final String jobId;
  final String jobName;
  final String status;
  final bool ready;
  final bool? successful;
  final Object? result;
  final String? error;

  factory BackgroundJobStatusModel.fromRunJson(Map<String, dynamic> json) {
    return BackgroundJobStatusModel(
      jobId: json['job_id'] as String? ?? '',
      jobName: json['job_name'] as String? ?? '',
      status: json['status'] as String? ?? 'PENDING',
      ready: false,
      successful: null,
      result: null,
      error: null,
    );
  }

  factory BackgroundJobStatusModel.fromStatusJson(Map<String, dynamic> json) {
    return BackgroundJobStatusModel(
      jobId: json['job_id'] as String? ?? '',
      jobName: json['job_name'] as String? ?? '',
      status: json['status'] as String? ?? 'PENDING',
      ready: json['ready'] as bool? ?? false,
      successful: json['successful'] as bool?,
      result: json['result'],
      error: json['error'] as String?,
    );
  }

  String get statusLabel {
    switch (status) {
      case 'SUCCESS':
        return 'نجحت';
      case 'FAILURE':
        return 'فشلت';
      case 'STARTED':
        return 'قيد التنفيذ';
      case 'PENDING':
        return 'بانتظار العامل';
      case 'RETRY':
        return 'إعادة محاولة';
      default:
        return status;
    }
  }

  String? get resultPreview {
    final payload = result;
    if (payload == null) {
      return null;
    }
    if (payload is String) {
      return payload;
    }
    return jsonEncode(payload);
  }
}

class AuditEventSummaryModel {
  AuditEventSummaryModel({
    required this.auditEventId,
    required this.queryText,
    required this.provider,
    required this.status,
    required this.latencyMs,
    required this.actorUserId,
    required this.actorTenantId,
    required this.actorProjectId,
    required this.sourceScope,
    required this.accessDecision,
    required this.accessReason,
  });

  final String auditEventId;
  final String queryText;
  final String provider;
  final String status;
  final int latencyMs;
  final String? actorUserId;
  final String? actorTenantId;
  final String? actorProjectId;
  final String? sourceScope;
  final String? accessDecision;
  final String? accessReason;

  factory AuditEventSummaryModel.fromJson(Map<String, dynamic> json) {
    return AuditEventSummaryModel(
      auditEventId: json['audit_event_id'] as String? ?? '',
      queryText: json['query_text'] as String? ?? '',
      provider: json['provider'] as String? ?? 'unknown',
      status: json['status'] as String? ?? 'unknown',
      latencyMs: json['latency_ms'] as int? ?? 0,
      actorUserId: json['actor_user_id'] as String?,
      actorTenantId: json['actor_tenant_id'] as String?,
      actorProjectId: json['actor_project_id'] as String?,
      sourceScope: json['source_scope'] as String?,
      accessDecision: json['access_decision'] as String?,
      accessReason: json['access_reason'] as String?,
    );
  }

  String get decisionLabel {
    switch (accessDecision) {
      case 'allowed':
        return 'مسموح';
      case 'blocked':
        return 'محجوب';
      case 'denied':
        return 'مرفوض';
      default:
        return 'غير محدد';
    }
  }

  String get statusLabel {
    switch (status) {
      case 'ok':
        return 'نجاح';
      case 'blocked':
        return 'محجوب';
      case 'denied':
        return 'مرفوض';
      case 'policy_change':
        return 'تغيير سياسة';
      default:
        return status;
    }
  }
}

class AuditAnswerSnapshotModel {
  AuditAnswerSnapshotModel({
    required this.status,
    required this.answer,
    required this.answerBrief,
    required this.answerDetail,
    required this.answerMode,
    required this.citations,
    required this.provider,
    required this.fallbackUsed,
    required this.providerError,
    required this.redactedQuery,
  });

  final String status;
  final String? answer;
  final String? answerBrief;
  final String? answerDetail;
  final String? answerMode;
  final List<CitationModel> citations;
  final String? provider;
  final bool? fallbackUsed;
  final String? providerError;
  final String? redactedQuery;

  factory AuditAnswerSnapshotModel.fromMetadata(Map<String, dynamic> metadata) {
    final raw =
        metadata['response_snapshot'] as Map<String, dynamic>? ?? const {};
    final citationsJson = raw['citations'] as List<dynamic>? ?? const [];
    return AuditAnswerSnapshotModel(
      status: raw['status'] as String? ?? 'unknown',
      answer: raw['answer'] as String?,
      answerBrief: raw['answer_brief'] as String?,
      answerDetail: raw['answer_detail'] as String?,
      answerMode: raw['answer_mode'] as String?,
      citations: citationsJson
          .map((item) => CitationModel.fromJson(item as Map<String, dynamic>))
          .toList(),
      provider: raw['provider'] as String?,
      fallbackUsed: raw['fallback_used'] as bool?,
      providerError: raw['provider_error'] as String?,
      redactedQuery: raw['redacted_query'] as String?,
    );
  }
}

class AuditEventDetailModel {
  AuditEventDetailModel({
    required this.auditEventId,
    required this.queryText,
    required this.provider,
    required this.status,
    required this.latencyMs,
    required this.accessDecision,
    required this.accessReason,
    required this.metadata,
    required this.answerSnapshot,
  });

  final String auditEventId;
  final String queryText;
  final String provider;
  final String status;
  final int latencyMs;
  final String? accessDecision;
  final String? accessReason;
  final Map<String, dynamic> metadata;
  final AuditAnswerSnapshotModel answerSnapshot;

  factory AuditEventDetailModel.fromJson(Map<String, dynamic> json) {
    final metadata = json['metadata'] as Map<String, dynamic>? ?? const {};
    return AuditEventDetailModel(
      auditEventId: json['audit_event_id'] as String? ?? '',
      queryText: json['query_text'] as String? ?? '',
      provider: json['provider'] as String? ?? 'unknown',
      status: json['status'] as String? ?? 'unknown',
      latencyMs: json['latency_ms'] as int? ?? 0,
      accessDecision: json['access_decision'] as String?,
      accessReason: json['access_reason'] as String?,
      metadata: metadata,
      answerSnapshot: AuditAnswerSnapshotModel.fromMetadata(metadata),
    );
  }

  String get statusLabel {
    switch (status) {
      case 'ok':
        return 'نجاح';
      case 'blocked':
        return 'محجوب';
      case 'denied':
        return 'مرفوض';
      default:
        return status;
    }
  }

  String get accessDecisionLabel {
    switch (accessDecision) {
      case 'allowed':
        return 'مسموح';
      case 'blocked':
        return 'محجوب';
      case 'denied':
        return 'مرفوض';
      default:
        return 'غير محدد';
    }
  }

  int get retrievalDiagnosticsCount =>
      RetrievalDiagnostic.listFromMetadata(metadata).length;

  int get queryTraceStepsCount =>
      QueryTraceStep.listFromMetadata(metadata).length;

  AnswerConfidence get confidence => AnswerConfidence.fromMetadata(metadata);

  AnswerProvenance get provenance => AnswerProvenance.fromMetadata(metadata);
}

class AppIdentityProfile {
  const AppIdentityProfile({
    required this.key,
    required this.label,
    required this.userId,
    required this.tenantId,
    required this.projectId,
    required this.roles,
    required this.permissions,
  });

  final String key;
  final String label;
  final String userId;
  final String tenantId;
  final String projectId;
  final List<String> roles;
  final List<String> permissions;
}

class MetricCountModel {
  MetricCountModel({required this.key, required this.count});

  final String key;
  final int count;

  factory MetricCountModel.fromJson(Map<String, dynamic> json) {
    return MetricCountModel(
      key: json['key'] as String? ?? '',
      count: json['count'] as int? ?? 0,
    );
  }
}

class RagResponse {
  RagResponse({
    required this.answer,
    required this.answerBrief,
    required this.answerDetail,
    required this.answerMode,
    required this.citations,
    required this.auditEventId,
    required this.status,
    required this.retrievalMetadata,
  });

  final String answer;
  final String answerBrief;
  final String? answerDetail;
  final String answerMode;
  final List<CitationModel> citations;
  final String auditEventId;
  final String status;
  final Map<String, dynamic> retrievalMetadata;

  factory RagResponse.fromJson(Map<String, dynamic> json) {
    final citationsJson = json['citations'] as List<dynamic>? ?? [];
    return RagResponse(
      answer: json['answer'] as String? ?? '',
      answerBrief: json['answer_brief'] as String? ?? '',
      answerDetail: json['answer_detail'] as String?,
      answerMode: json['answer_mode'] as String? ?? 'brief_only',
      citations: citationsJson
          .map((item) => CitationModel.fromJson(item as Map<String, dynamic>))
          .toList(),
      auditEventId: json['audit_event_id'] as String? ?? '',
      status: json['status'] as String? ?? 'unknown',
      retrievalMetadata:
          (json['retrieval_metadata'] as Map<String, dynamic>?) ?? const {},
    );
  }

  String? get admissionRoute => retrievalMetadata['admission_route'] as String?;

  bool get retrievalGateStopped =>
      retrievalMetadata['retrieval_gate_allowed'] == false;

  bool get isGuidanceResponse {
    final route = admissionRoute;
    return route == 'greeting_only' ||
        route == 'out_of_scope' ||
        route == 'ambiguous_labor_question' ||
        retrievalGateStopped;
  }

  String get guidanceTitle {
    if (retrievalGateStopped) {
      return 'نحتاج سؤالًا أوضح للبحث في المصادر';
    }
    switch (admissionRoute) {
      case 'greeting_only':
        return 'كيف أقدر أساعدك في نظام العمل؟';
      case 'out_of_scope':
        return 'هذا خارج نطاق المنصة';
      case 'ambiguous_labor_question':
        return 'نحتاج تحديد موضوع الاستفسار';
      default:
        return 'توجيه قبل البحث';
    }
  }

  IconData get guidanceIcon {
    if (retrievalGateStopped) {
      return Icons.manage_search_rounded;
    }
    switch (admissionRoute) {
      case 'greeting_only':
        return Icons.support_agent_rounded;
      case 'out_of_scope':
        return Icons.block_rounded;
      case 'ambiguous_labor_question':
        return Icons.help_outline_rounded;
      default:
        return Icons.route_rounded;
    }
  }

  Color get guidanceAccent {
    if (retrievalGateStopped) {
      return const Color(0xFFC79B45);
    }
    switch (admissionRoute) {
      case 'greeting_only':
        return const Color(0xFF0E6B52);
      case 'out_of_scope':
        return const Color(0xFFB85C38);
      case 'ambiguous_labor_question':
        return const Color(0xFFC79B45);
      default:
        return const Color(0xFF0E6B52);
    }
  }

  String get guidanceRouteLabel {
    if (retrievalGateStopped) {
      return 'مصادر غير كافية';
    }
    switch (admissionRoute) {
      case 'greeting_only':
        return 'تحية';
      case 'out_of_scope':
        return 'خارج النطاق';
      case 'ambiguous_labor_question':
        return 'يحتاج توضيح';
      default:
        return 'توجيه';
    }
  }
}

String resolveDownloadFileName(
  String? contentDisposition, {
  required String fallback,
}) {
  if (contentDisposition == null || contentDisposition.isEmpty) {
    return fallback;
  }

  final match = RegExp(
    r'filename=\"?([^\";]+)\"?',
  ).firstMatch(contentDisposition);
  if (match == null) {
    return fallback;
  }

  final fileName = match.group(1)?.trim();
  if (fileName == null || fileName.isEmpty) {
    return fallback;
  }
  return fileName;
}

class AnswerProvenance {
  const AnswerProvenance({
    required this.primarySourceType,
    required this.primarySourceTrust,
    required this.usedOfficialExcerpt,
  });

  final String primarySourceType;
  final String primarySourceTrust;
  final bool usedOfficialExcerpt;

  factory AnswerProvenance.fromMetadata(Map<String, dynamic> metadata) {
    return AnswerProvenance(
      primarySourceType:
          metadata['answer_primary_source_type'] as String? ?? 'unknown',
      primarySourceTrust:
          metadata['answer_primary_source_trust'] as String? ?? 'unknown',
      usedOfficialExcerpt:
          metadata['answer_used_official_excerpt'] as bool? ?? false,
    );
  }

  String get sourceLabel {
    switch (primarySourceType) {
      case 'official_excerpt':
        return 'مقتطف رسمي مباشر';
      case 'content_ar':
        return 'ملخص عربي منظم';
      case 'none':
        return 'لا يوجد';
      default:
        return 'سياق مشتق';
    }
  }

  String get trustLabel {
    switch (primarySourceTrust) {
      case 'trusted_official_excerpt':
        return 'وثوق مرتفع';
      case 'official_excerpt':
        return 'وثوق رسمي';
      case 'curated_arabic_summary':
        return 'وثوق تشغيلي';
      default:
        return 'وثوق غير محدد';
    }
  }

  String get explanation {
    if (primarySourceTrust == 'trusted_official_excerpt') {
      return 'اعتمد الجواب مباشرة على فقرة عربية رسمية عالية الثقة من المصدر الأساسي.';
    }
    if (primarySourceType == 'official_excerpt') {
      return 'اعتمد الجواب على مقتطف رسمي عربي لدعم الإجابة بشكل مباشر.';
    }
    if (primarySourceType == 'content_ar') {
      return 'اعتمد الجواب على ملخص عربي منظم عندما كان أوضح من المقتطف الرسمي الخام.';
    }
    return 'تم تشكيل الجواب من أفضل سياق متاح داخل الحزمة الحالية.';
  }
}

class AnswerConfidence {
  const AnswerConfidence({required this.level, required this.reason});

  final String level;
  final String reason;

  factory AnswerConfidence.fromMetadata(Map<String, dynamic> metadata) {
    return AnswerConfidence(
      level:
          metadata['answer_confidence_level'] as String? ?? 'review_required',
      reason: metadata['answer_confidence_reason'] as String? ?? 'unknown',
    );
  }

  String get label {
    switch (level) {
      case 'high':
        return 'ثقة مرتفعة';
      case 'operational':
        return 'ثقة تشغيلية';
      default:
        return 'يلزم مراجعة بشرية';
    }
  }

  String get explanation {
    switch (reason) {
      case 'trusted_official_excerpt':
        return 'تم بناء الجواب على مقتطف عربي رسمي موثوق ومباشر من المصدر الأساسي.';
      case 'official_excerpt':
        return 'تم دعم الجواب بمقتطف رسمي عربي، لكن بدرجة حوكمة أقل من المصادر الأكثر توثيقًا.';
      case 'curated_arabic_summary':
        return 'تم بناء الجواب على ملخص عربي منظم وملائم تشغيليًا عندما كان أوضح من النص الخام.';
      case 'limited_context_or_fallback':
        return 'السياق محدود أو تم استخدام fallback، لذلك يفضّل التحقق البشري قبل الاعتماد النهائي.';
      case 'guardrail_blocked':
        return 'تم إيقاف الطلب قبل توليد الجواب، لذلك لا يمكن منح مستوى ثقة صالح.';
      default:
        return 'يُفضّل اعتبار هذه الإجابة نقطة انطلاق ومراجعتها بشريًا عند الحاجة.';
    }
  }

  Color get color {
    switch (level) {
      case 'high':
        return const Color(0xFF17C392);
      case 'operational':
        return const Color(0xFFC79B45);
      default:
        return const Color(0xFFFFB380);
    }
  }
}

class RetrievalDiagnostic {
  const RetrievalDiagnostic({
    required this.rank,
    required this.chunkId,
    required this.documentId,
    required this.title,
    required this.sectionType,
    required this.score,
    required this.vectorScore,
    required this.selectedForAnswer,
    required this.selectedForCitation,
    required this.isPrimaryAnswerContext,
    required this.sourceTrust,
  });

  final int rank;
  final String chunkId;
  final String documentId;
  final String title;
  final String sectionType;
  final double score;
  final double vectorScore;
  final bool selectedForAnswer;
  final bool selectedForCitation;
  final bool isPrimaryAnswerContext;
  final String sourceTrust;

  factory RetrievalDiagnostic.fromJson(Map<String, dynamic> json) {
    return RetrievalDiagnostic(
      rank: json['rank'] as int? ?? 0,
      chunkId: json['chunk_id'] as String? ?? '',
      documentId: json['document_id'] as String? ?? '',
      title: json['title'] as String? ?? '',
      sectionType: json['section_type'] as String? ?? '',
      score: (json['score'] as num?)?.toDouble() ?? 0,
      vectorScore: (json['vector_score'] as num?)?.toDouble() ?? 0,
      selectedForAnswer: json['selected_for_answer'] as bool? ?? false,
      selectedForCitation: json['selected_for_citation'] as bool? ?? false,
      isPrimaryAnswerContext:
          json['is_primary_answer_context'] as bool? ?? false,
      sourceTrust: json['source_trust'] as String? ?? 'unknown',
    );
  }

  static List<RetrievalDiagnostic> listFromMetadata(
    Map<String, dynamic> metadata,
  ) {
    final raw = metadata['retrieval_diagnostics'] as List<dynamic>? ?? const [];
    return raw
        .map(
          (item) => RetrievalDiagnostic.fromJson(item as Map<String, dynamic>),
        )
        .toList();
  }

  String get sourceLabel {
    switch (sectionType) {
      case 'official_excerpt':
        return 'رسمي مباشر';
      case 'content_ar':
        return 'ملخص عربي';
      default:
        return sectionType;
    }
  }

  String get trustLabel {
    switch (sourceTrust) {
      case 'trusted_official_excerpt':
        return 'رسمي موثوق';
      case 'official_excerpt':
        return 'رسمي';
      case 'curated_arabic_summary':
        return 'تشغيلي';
      default:
        return 'مشتق';
    }
  }
}

class QueryTraceStep {
  const QueryTraceStep({
    required this.step,
    required this.title,
    required this.status,
    required this.detail,
  });

  final String step;
  final String title;
  final String status;
  final String detail;

  factory QueryTraceStep.fromJson(Map<String, dynamic> json) {
    return QueryTraceStep(
      step: json['step'] as String? ?? '',
      title: json['title'] as String? ?? '',
      status: json['status'] as String? ?? 'unknown',
      detail: json['detail'] as String? ?? '',
    );
  }

  static List<QueryTraceStep> listFromMetadata(Map<String, dynamic> metadata) {
    final raw = metadata['query_trace_timeline'] as List<dynamic>? ?? const [];
    return raw
        .map((item) => QueryTraceStep.fromJson(item as Map<String, dynamic>))
        .toList();
  }

  Color get color {
    switch (status) {
      case 'ok':
        return const Color(0xFF17C392);
      case 'warning':
        return const Color(0xFFC79B45);
      case 'blocked':
        return const Color(0xFFFF7D7D);
      default:
        return const Color(0xFF7DC6FF);
    }
  }

  IconData get icon {
    switch (status) {
      case 'ok':
        return Icons.check_circle_outline_rounded;
      case 'warning':
        return Icons.warning_amber_rounded;
      case 'blocked':
        return Icons.block_rounded;
      default:
        return Icons.radio_button_checked_rounded;
    }
  }
}

class CitationModel {
  CitationModel({
    required this.chunkId,
    required this.sectionType,
    required this.title,
    required this.snippet,
    required this.score,
    required this.sourceUrl,
  });

  final String chunkId;
  final String sectionType;
  final String title;
  final String snippet;
  final double score;
  final String sourceUrl;

  factory CitationModel.fromJson(Map<String, dynamic> json) {
    return CitationModel(
      chunkId: json['chunk_id'] as String? ?? '',
      sectionType: json['section_type'] as String? ?? '',
      title: json['title'] as String? ?? '',
      snippet: json['snippet'] as String? ?? '',
      score: (json['score'] as num?)?.toDouble() ?? 0,
      sourceUrl: json['source_url'] as String? ?? '',
    );
  }
}

class _AnswerProvenancePanel extends StatelessWidget {
  const _AnswerProvenancePanel({required this.provenance});

  final AnswerProvenance provenance;

  @override
  Widget build(BuildContext context) {
    final highlight =
        provenance.primarySourceTrust == 'trusted_official_excerpt'
        ? const Color(0xFF17C392)
        : provenance.primarySourceType == 'official_excerpt'
        ? const Color(0xFFC79B45)
        : const Color(0xFF2F80ED);

    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE2E9E5)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.fact_check_rounded, color: highlight, size: 20),
                const SizedBox(width: 10),
                Text(
                  'كيف بُني هذا الجواب؟',
                  style: Theme.of(
                    context,
                  ).textTheme.titleLarge?.copyWith(fontSize: 18),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                _InfoTag(
                  label: 'المصدر الأساسي',
                  value: provenance.sourceLabel,
                ),
                _InfoTag(label: 'مستوى الثقة', value: provenance.trustLabel),
                _InfoTag(
                  label: 'مقتطف رسمي',
                  value: provenance.usedOfficialExcerpt
                      ? 'مستخدم'
                      : 'غير مستخدم',
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              provenance.explanation,
              style: Theme.of(
                context,
              ).textTheme.bodyMedium?.copyWith(color: const Color(0xFF31433D)),
            ),
          ],
        ),
      ),
    );
  }
}

class _AnswerConfidencePanel extends StatelessWidget {
  const _AnswerConfidencePanel({required this.confidence});

  final AnswerConfidence confidence;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE2E9E5)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: confidence.color.withValues(alpha: 0.16),
              ),
              child: Icon(
                Icons.verified_outlined,
                color: confidence.color,
                size: 22,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    confidence.label,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                      fontSize: 18,
                      color: const Color(0xFF14221D),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    confidence.explanation,
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: const Color(0xFF526761),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _RetrievalDiagnosticsPanel extends StatelessWidget {
  const _RetrievalDiagnosticsPanel({required this.diagnostics});

  final List<RetrievalDiagnostic> diagnostics;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'تشخيص الاسترجاع',
          style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
        ),
        const SizedBox(height: 10),
        Text(
          'عرض إداري يوضح ما الذي استُرجع، وما الذي استُخدم فعلًا في الجواب، وما مستوى الوثوق لكل chunk.',
          style: theme.textTheme.bodyMedium,
        ),
        const SizedBox(height: 12),
        ...diagnostics.map(
          (item) => Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: item.isPrimaryAnswerContext
                    ? const Color(0x1217C392)
                    : const Color(0xFFF7FAF7),
                borderRadius: BorderRadius.circular(18),
                border: Border.all(
                  color: item.isPrimaryAnswerContext
                      ? const Color(0x4417C392)
                      : const Color(0xFFE2E9E5),
                ),
              ),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            '#${item.rank} ${item.title}',
                            style: theme.textTheme.bodyLarge?.copyWith(
                              color: const Color(0xFF14221D),
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                        if (item.isPrimaryAnswerContext)
                          const _TinyStatusChip(label: 'أساس الجواب', ok: true),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        _InfoTag(label: 'المصدر', value: item.sourceLabel),
                        _InfoTag(label: 'الوثوق', value: item.trustLabel),
                        _InfoTag(
                          label: 'الدرجة',
                          value: item.score.toStringAsFixed(3),
                        ),
                        _InfoTag(
                          label: 'Vector',
                          value: item.vectorScore.toStringAsFixed(3),
                        ),
                        _InfoTag(
                          label: 'في الجواب',
                          value: item.selectedForAnswer ? 'نعم' : 'لا',
                        ),
                        _InfoTag(
                          label: 'في المراجع',
                          value: item.selectedForCitation ? 'نعم' : 'لا',
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _QueryTraceTimelinePanel extends StatelessWidget {
  const _QueryTraceTimelinePanel({required this.steps});

  final List<QueryTraceStep> steps;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'تسلسل المعالجة',
          style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
        ),
        const SizedBox(height: 10),
        Text(
          'عرض سردي يوضح كيف انتقل النظام من السؤال إلى الجواب النهائي.',
          style: theme.textTheme.bodyMedium,
        ),
        const SizedBox(height: 12),
        ...steps.asMap().entries.map(
          (entry) => Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Column(
                  children: [
                    Container(
                      width: 34,
                      height: 34,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: entry.value.color.withValues(alpha: 0.16),
                      ),
                      child: Icon(
                        entry.value.icon,
                        color: entry.value.color,
                        size: 18,
                      ),
                    ),
                    if (entry.key != steps.length - 1)
                      Container(
                        width: 2,
                        height: 34,
                        color: const Color(0xFFDCE8E1),
                      ),
                  ],
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          entry.value.title,
                          style: theme.textTheme.bodyLarge?.copyWith(
                            color: const Color(0xFF14221D),
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          entry.value.detail,
                          style: theme.textTheme.bodyMedium,
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _BackgroundGlow extends StatefulWidget {
  const _BackgroundGlow();

  @override
  State<_BackgroundGlow> createState() => _BackgroundGlowState();
}

class _BackgroundGlowState extends State<_BackgroundGlow>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 18),
    )..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final wave = _controller.value * math.pi * 2;
        return Stack(
          children: [
            Positioned.fill(
              child: DecoratedBox(
                decoration: const BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topRight,
                    end: Alignment.bottomLeft,
                    colors: [
                      Color(0xFFFFFFFF),
                      Color(0xFFF7FAF4),
                      Color(0xFFF1F7F2),
                    ],
                  ),
                ),
              ),
            ),
            Positioned(
              top: -170 + math.sin(wave) * 22,
              right: -80 + math.cos(wave) * 18,
              child: _GlowOrb(
                size: 430,
                colors: const [Color(0x330E6B52), Color(0x000E6B52)],
              ),
            ),
            Positioned(
              top: 210 + math.cos(wave * .8) * 24,
              left: -130 + math.sin(wave * .7) * 18,
              child: _GlowOrb(
                size: 340,
                colors: const [Color(0x30C79B45), Color(0x00C79B45)],
              ),
            ),
            Positioned(
              bottom: -110 + math.sin(wave * .65) * 20,
              right: 120 + math.cos(wave * .75) * 28,
              child: _GlowOrb(
                size: 320,
                colors: const [Color(0x2417A97C), Color(0x0017A97C)],
              ),
            ),
            Positioned(
              top: 120 + math.sin(wave * .55) * 14,
              right: 420 + math.cos(wave * .45) * 18,
              child: _GlowOrb(
                size: 220,
                colors: const [Color(0x18B9D8C7), Color(0x00B9D8C7)],
              ),
            ),
          ],
        );
      },
    );
  }
}

class _GlowOrb extends StatelessWidget {
  const _GlowOrb({required this.size, required this.colors});

  final double size;
  final List<Color> colors;

  @override
  Widget build(BuildContext context) {
    return IgnorePointer(
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          gradient: RadialGradient(colors: colors),
        ),
      ),
    );
  }
}

class _GlassPanel extends StatelessWidget {
  const _GlassPanel({
    required this.child,
    this.padding = const EdgeInsets.all(20),
  });

  final Widget child;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(28),
        gradient: LinearGradient(
          begin: Alignment.topRight,
          end: Alignment.bottomLeft,
          colors: [
            Colors.white.withValues(alpha: .94),
            const Color(0xFFFBFDF9).withValues(alpha: .92),
          ],
        ),
        border: Border.all(color: const Color(0xFFE0E9E3)),
        boxShadow: const [
          BoxShadow(
            color: Color(0x160E6B52),
            blurRadius: 34,
            offset: Offset(0, 22),
          ),
          BoxShadow(
            color: Color(0x0FC79B45),
            blurRadius: 18,
            offset: Offset(0, 6),
          ),
        ],
      ),
      child: Padding(padding: padding, child: child),
    );
  }
}

class _GuidanceResultPanel extends StatelessWidget {
  const _GuidanceResultPanel({
    required this.response,
    required this.onSuggestionSelected,
  });

  final RagResponse response;
  final ValueChanged<String> onSuggestionSelected;

  static const _suggestions = [
    'كم عدد أيام الإجازة السنوية بعد خمس سنوات خدمة؟',
    'كيف تحسب مكافأة نهاية الخدمة؟',
    'ما مدة فترة التجربة في عقد العمل؟',
    'متى يستحق العامل أجر العمل الإضافي؟',
  ];

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final accent = response.guidanceAccent;
    final answer = response.answerBrief.isNotEmpty
        ? response.answerBrief
        : response.answer;

    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(26),
        gradient: LinearGradient(
          begin: Alignment.topRight,
          end: Alignment.bottomLeft,
          colors: [accent.withValues(alpha: .12), const Color(0xFFFFFFFF)],
        ),
        border: Border.all(color: accent.withValues(alpha: .28)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(22),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 54,
                  height: 54,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: accent.withValues(alpha: .14),
                  ),
                  child: Icon(response.guidanceIcon, color: accent, size: 28),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _TinyPill(label: response.guidanceRouteLabel),
                      const SizedBox(height: 10),
                      Text(
                        response.guidanceTitle,
                        style: theme.textTheme.titleLarge,
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Text(
              answer,
              style: theme.textTheme.bodyLarge?.copyWith(
                color: const Color(0xFF14221D),
                fontSize: 17,
              ),
            ),
            const SizedBox(height: 18),
            Text(
              'جرّب أحد هذه الاستفسارات داخل نطاق نظام العمل:',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: const Color(0xFF526761),
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: _suggestions
                  .map(
                    (question) => _GuidanceSuggestionChip(
                      label: question,
                      onTap: () => onSuggestionSelected(question),
                    ),
                  )
                  .toList(),
            ),
          ],
        ),
      ),
    );
  }
}

class _GuidanceSuggestionChip extends StatelessWidget {
  const _GuidanceSuggestionChip({required this.label, required this.onTap});

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(999),
      onTap: onTap,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: const Color(0xFFDCE8E1)),
          boxShadow: const [
            BoxShadow(
              color: Color(0x0F0E6B52),
              blurRadius: 14,
              offset: Offset(0, 8),
            ),
          ],
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.north_west_rounded,
                size: 16,
                color: Color(0xFF0E6B52),
              ),
              const SizedBox(width: 7),
              Flexible(
                child: Text(
                  label,
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    color: const Color(0xFF14221D),
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TopBadge extends StatelessWidget {
  const _TopBadge({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFF2F8F4),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: const Color(0xFFD7E7DD)),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 18, color: const Color(0xFF0E6B52)),
            const SizedBox(width: 8),
            Text(
              label,
              style: const TextStyle(
                color: Color(0xFF183128),
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ProfileChip extends StatelessWidget {
  const _ProfileChip({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(999),
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 220),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: selected ? const Color(0xFFE8F4EC) : Colors.white,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(
            color: selected ? const Color(0xFFBFD9C9) : const Color(0xFFE0E9E3),
          ),
          boxShadow: selected
              ? const [
                  BoxShadow(
                    color: Color(0x1F0E6B52),
                    blurRadius: 18,
                    offset: Offset(0, 8),
                  ),
                ]
              : null,
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              selected
                  ? Icons.verified_user_rounded
                  : Icons.person_outline_rounded,
              size: 18,
              color: selected
                  ? const Color(0xFF0E6B52)
                  : const Color(0xFF667972),
            ),
            const SizedBox(width: 8),
            Text(
              label,
              style: TextStyle(
                color: selected
                    ? const Color(0xFF14221D)
                    : const Color(0xFF667972),
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MetricChip extends StatelessWidget {
  const _MetricChip({required this.title, required this.value});

  final String title;
  final String value;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE0E9E3)),
        boxShadow: const [
          BoxShadow(
            color: Color(0x100E6B52),
            blurRadius: 20,
            offset: Offset(0, 12),
          ),
        ],
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(title, style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: 6),
            Text(
              value,
              style: const TextStyle(
                color: Color(0xFF14221D),
                fontSize: 18,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ReadinessRow extends StatelessWidget {
  const _ReadinessRow({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.ok,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final bool ok;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(22),
          color: Colors.white,
          border: Border.all(color: const Color(0xFFE0E9E3)),
          boxShadow: const [
            BoxShadow(
              color: Color(0x0F0E6B52),
              blurRadius: 16,
              offset: Offset(0, 10),
            ),
          ],
        ),
        child: ListTile(
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 14,
            vertical: 4,
          ),
          leading: CircleAvatar(
            backgroundColor: ok
                ? const Color(0x2217C392)
                : const Color(0x22FF9C66),
            child: Icon(
              icon,
              color: ok ? const Color(0xFF17C392) : const Color(0xFFFFB380),
            ),
          ),
          title: Text(
            title,
            style: const TextStyle(
              color: Color(0xFF14221D),
              fontWeight: FontWeight.w700,
            ),
          ),
          subtitle: Text(
            subtitle,
            style: const TextStyle(color: Color(0xFF667972)),
          ),
          trailing: Icon(
            ok ? Icons.check_circle_rounded : Icons.schedule_rounded,
            color: ok ? const Color(0xFF17C392) : const Color(0xFFFFB380),
          ),
        ),
      ),
    );
  }
}

class _StatusBanner extends StatelessWidget {
  const _StatusBanner({
    required this.icon,
    required this.color,
    required this.message,
  });

  final IconData icon;
  final Color color;
  final String message;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: color.withValues(alpha: .12),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: color.withValues(alpha: .45)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Row(
          children: [
            Icon(icon, color: color),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                message,
                style: const TextStyle(
                  color: Color(0xFF14221D),
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _HintPill extends StatelessWidget {
  const _HintPill({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: const Color(0xFFDCE8E1)),
        color: const Color(0xFFF7FAF7),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: Text(
          label,
          style: const TextStyle(
            color: Color(0xFF526761),
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
    );
  }
}

class _MetricListPanel extends StatelessWidget {
  const _MetricListPanel({
    required this.title,
    required this.items,
    required this.emptyLabel,
  });

  final String title;
  final List<MetricCountModel> items;
  final String emptyLabel;

  @override
  Widget build(BuildContext context) {
    final shownItems = items.take(3).toList();
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(22),
        color: const Color(0xFFF7FAF7),
        border: Border.all(color: const Color(0xFFE2E9E5)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                color: const Color(0xFF14221D),
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 10),
            if (shownItems.isEmpty)
              Text(emptyLabel, style: Theme.of(context).textTheme.bodyMedium)
            else
              ...shownItems.map(
                (item) => Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          item.key,
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFFE7F4EC),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          '${item.count}',
                          style: const TextStyle(
                            color: Color(0xFF0E6B52),
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _AuditEventCard extends StatelessWidget {
  const _AuditEventCard({
    required this.event,
    required this.highlighted,
    required this.downloading,
    required this.onSelect,
    required this.onDownload,
  });

  final AuditEventSummaryModel event;
  final bool highlighted;
  final bool downloading;
  final VoidCallback? onSelect;
  final VoidCallback? onDownload;

  Color get _decisionColor {
    switch (event.accessDecision) {
      case 'allowed':
        return const Color(0xFF17C392);
      case 'blocked':
        return const Color(0xFFFFB380);
      case 'denied':
        return const Color(0xFFFF7D7D);
      default:
        return const Color(0xFF8AA8C7);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: highlighted ? const Color(0xFFFFF8E7) : const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(
          color: highlighted
              ? const Color(0xFFE5CA7C)
              : const Color(0xFFE2E9E5),
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    event.queryText,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.bodyLarge?.copyWith(
                      color: const Color(0xFF14221D),
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                _TinyStatusChip(
                  label: event.statusLabel,
                  ok: event.status == 'ok',
                ),
              ],
            ),
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _InlineMetaPill(
                  label: event.decisionLabel,
                  color: _decisionColor,
                ),
                _InlineMetaPill(
                  label: '${event.latencyMs} ms',
                  color: const Color(0xFF8AA8C7),
                ),
                if (event.sourceScope != null && event.sourceScope!.isNotEmpty)
                  _InlineMetaPill(
                    label: event.sourceScope!,
                    color: const Color(0xFFC79B45),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            Text(
              event.accessReason ?? 'لا يوجد سبب مسجل',
              style: theme.textTheme.bodyMedium,
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Audit ID: ${event.auditEventId}',
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: const Color(0xFF667972),
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                const SizedBox(width: 12),
                OutlinedButton.icon(
                  onPressed: onSelect,
                  icon: const Icon(Icons.visibility_rounded),
                  label: const Text('عرض التفاصيل'),
                ),
                const SizedBox(width: 10),
                OutlinedButton.icon(
                  onPressed: onDownload,
                  icon: downloading
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.download_rounded),
                  label: Text(downloading ? 'جارٍ التنزيل...' : 'تنزيل الحزمة'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _AuditComparisonPanel extends StatelessWidget {
  const _AuditComparisonPanel({required this.primary, required this.secondary});

  final AuditEventDetailModel primary;
  final AuditEventDetailModel secondary;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE2E9E5)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'مقارنة الحدثين',
              style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
            ),
            const SizedBox(height: 10),
            Text(
              'مقارنة سريعة بين الحدث الأساسي والحدث المختار من حيث القرار والثقة والمصدر والتشخيص.',
              style: theme.textTheme.bodyMedium,
            ),
            const SizedBox(height: 14),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: _AuditComparisonColumn(
                    label: 'الحدث الأساسي',
                    event: primary,
                    highlighted: true,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _AuditComparisonColumn(
                    label: 'الحدث المقارن',
                    event: secondary,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _AuditComparisonColumn extends StatelessWidget {
  const _AuditComparisonColumn({
    required this.label,
    required this.event,
    this.highlighted = false,
  });

  final String label;
  final AuditEventDetailModel event;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: highlighted ? const Color(0xFFE8F4EC) : Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: highlighted
              ? const Color(0xFFBFD9C9)
              : const Color(0xFFE2E9E5),
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              label,
              style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                color: const Color(0xFF14221D),
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 10),
            _InfoTag(label: 'الحالة', value: event.statusLabel),
            const SizedBox(height: 8),
            _InfoTag(label: 'القرار', value: event.accessDecisionLabel),
            const SizedBox(height: 8),
            _InfoTag(label: 'الثقة', value: event.confidence.label),
            const SizedBox(height: 8),
            _InfoTag(label: 'المصدر', value: event.provenance.sourceLabel),
            const SizedBox(height: 8),
            _InfoTag(
              label: 'التشخيص',
              value: '${event.retrievalDiagnosticsCount} مقاطع',
            ),
            const SizedBox(height: 8),
            _InfoTag(
              label: 'التتبع',
              value: '${event.queryTraceStepsCount} خطوات',
            ),
          ],
        ),
      ),
    );
  }
}

class _InlineMetaPill extends StatelessWidget {
  const _InlineMetaPill({required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: color.withValues(alpha: .14),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: .4)),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        child: Text(
          label,
          style: TextStyle(color: color, fontWeight: FontWeight.w700),
        ),
      ),
    );
  }
}

class _TinyStatusChip extends StatelessWidget {
  const _TinyStatusChip({required this.label, required this.ok});

  final String label;
  final bool ok;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: ok ? const Color(0x2217C392) : const Color(0x22FF9C66),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: Text(
          label,
          style: TextStyle(
            color: ok ? const Color(0xFF17C392) : const Color(0xFFFFB380),
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}

class _CitationCard extends StatelessWidget {
  const _CitationCard({
    required this.citation,
    this.emphasisLabel,
    this.highlighted = false,
  });

  final CitationModel citation;
  final String? emphasisLabel;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: highlighted ? const Color(0xFFFFF8E7) : const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(
          color: highlighted
              ? const Color(0xFFE5CA7C)
              : const Color(0xFFE2E9E5),
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (emphasisLabel != null) ...[
                        _TinyPill(label: emphasisLabel!),
                        const SizedBox(height: 8),
                      ],
                      Text(
                        citation.title,
                        style: const TextStyle(
                          color: Color(0xFF14221D),
                          fontWeight: FontWeight.w700,
                          fontSize: 16,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        citation.sectionType == 'official_excerpt'
                            ? 'مقتطف رسمي داعم'
                            : 'خلاصة تشغيلية معتمدة',
                        style: const TextStyle(
                          color: Color(0xFF667972),
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 10),
                DecoratedBox(
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: const Color(0xFFE2E9E5)),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 8,
                    ),
                    child: Text(
                      'Score ${citation.score.toStringAsFixed(2)}',
                      style: const TextStyle(color: Color(0xFFC79B45)),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Text(
              citation.snippet,
              style: const TextStyle(color: Color(0xFF31433D), height: 1.6),
            ),
            const SizedBox(height: 10),
            Text(
              citation.sourceUrl,
              style: const TextStyle(color: Color(0xFF0E6B52)),
            ),
          ],
        ),
      ),
    );
  }
}

class _PrimaryCitationPanel extends StatelessWidget {
  const _PrimaryCitationPanel({required this.citation});

  final CitationModel citation;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(22),
        gradient: const LinearGradient(
          begin: Alignment.topRight,
          end: Alignment.bottomLeft,
          colors: [Color(0xFFE8F4EC), Color(0xFFF9FCFA)],
        ),
        border: Border.all(color: const Color(0xFFBFD9C9)),
      ),
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Row(
              children: [
                Icon(Icons.gavel_rounded, color: Color(0xFF17C392), size: 20),
                SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'المرجع الأساسي الذي بُنيت عليه الإجابة',
                    style: TextStyle(
                      color: Color(0xFF14221D),
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              citation.title,
              style: const TextStyle(
                color: Color(0xFF14221D),
                fontWeight: FontWeight.w700,
                fontSize: 16,
              ),
            ),
            const SizedBox(height: 10),
            Text(
              citation.snippet,
              style: const TextStyle(color: Color(0xFF31433D), height: 1.7),
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                _TinyPill(
                  label: citation.sectionType == 'official_excerpt'
                      ? 'نص رسمي داعم'
                      : 'أقوى دليل مباشر',
                ),
                Text(
                  citation.sourceUrl,
                  style: const TextStyle(color: Color(0xFF0E6B52)),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _TinyPill extends StatelessWidget {
  const _TinyPill({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFE8F4EC),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: const Color(0xFFBFD9C9)),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        child: Text(
          label,
          style: const TextStyle(
            color: Color(0xFF0E6B52),
            fontSize: 12,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}

class _InfoTag extends StatelessWidget {
  const _InfoTag({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: const Color(0xFFF7FAF7),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE2E9E5)),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: RichText(
          text: TextSpan(
            style: const TextStyle(height: 1.5),
            children: [
              TextSpan(
                text: '$label: ',
                style: const TextStyle(
                  color: Color(0xFF667972),
                  fontWeight: FontWeight.w700,
                ),
              ),
              TextSpan(
                text: value,
                style: const TextStyle(color: Color(0xFF14221D)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
