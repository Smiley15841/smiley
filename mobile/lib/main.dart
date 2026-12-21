import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';

const String kSupabaseUrl = String.fromEnvironment('SUPABASE_URL');
const String kSupabaseKey = String.fromEnvironment('SUPABASE_PUBLISHABLE_KEY');
const String kApiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://10.0.2.2:8000');

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (kSupabaseUrl.isNotEmpty && kSupabaseKey.isNotEmpty) {
    await Supabase.initialize(url: kSupabaseUrl, anonKey: kSupabaseKey);
  }
  runApp(const SmileyMobileApp());
}

class SmileyMobileApp extends StatelessWidget {
  const SmileyMobileApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Smiley — Chief of Staff',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        scaffoldBackgroundColor: const Color(0xFFF7F6F2),
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF1B4332),
          surface: Colors.white,
        ),
        useMaterial3: true,
      ),
      home: const SmileyAuthGate(),
    );
  }
}

class SmileyAuthGate extends StatefulWidget {
  const SmileyAuthGate({super.key});

  @override
  State<SmileyAuthGate> createState() => _SmileyAuthGateState();
}

class _SmileyAuthGateState extends State<SmileyAuthGate> {
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  String? _error;
  bool _loading = false;

  Future<void> _signIn() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await Supabase.instance.client.auth.signInWithPassword(
        email: _emailCtrl.text.trim(),
        password: _passCtrl.text,
      );
      setState(() {});
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = Supabase.instance.client.auth.currentSession;
    if (session != null) {
      return const SmileyHomeShell();
    }
    return Scaffold(
      appBar: AppBar(title: const Text('Smiley — Sign In'), backgroundColor: const Color(0xFFF7F6F2)),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(controller: _emailCtrl, decoration: const InputDecoration(labelText: 'Email')),
            const SizedBox(height: 12),
            TextField(controller: _passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Password')),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(_error!, style: const TextStyle(color: Color(0xFF991B1B))),
            ],
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _loading ? null : _signIn,
              child: Text(_loading ? 'Signing in...' : 'Sign In'),
            ),
          ],
        ),
      ),
    );
  }
}

class SmileyHomeShell extends StatefulWidget {
  const SmileyHomeShell({super.key});

  @override
  State<SmileyHomeShell> createState() => _SmileyHomeShellState();
}

class _SmileyHomeShellState extends State<SmileyHomeShell> {
  int _tabIndex = 0;
  final _cmdCtrl = TextEditingController();
  String _commandReply = '';
  List<dynamic> _tasks = [];
  List<dynamic> _approvals = [];
  List<dynamic> _units = [];
  bool _busy = false;

  Map<String, String> _headers() {
    final token = Supabase.instance.client.auth.currentSession?.accessToken ?? '';
    return {'Authorization': 'Bearer $token', 'Content-Type': 'application/json'};
  }

  Future<void> _refresh() async {
    setState(() => _busy = true);
    try {
      final h = _headers();
      final tResp = await http.get(Uri.parse('$kApiBaseUrl/api/v1/tasks'), headers: h);
      final aResp = await http.get(Uri.parse('$kApiBaseUrl/api/v1/approvals?status=pending'), headers: h);
      final uResp = await http.get(Uri.parse('$kApiBaseUrl/api/v1/tutor/units'), headers: h);
      setState(() {
        if (tResp.statusCode == 200) _tasks = jsonDecode(tResp.body) as List<dynamic>;
        if (aResp.statusCode == 200) _approvals = jsonDecode(aResp.body) as List<dynamic>;
        if (uResp.statusCode == 200) _units = jsonDecode(uResp.body) as List<dynamic>;
      });
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _runCommand() async {
    if (_cmdCtrl.text.trim().isEmpty) return;
    setState(() => _busy = true);
    try {
      final resp = await http.post(
        Uri.parse('$kApiBaseUrl/api/v1/ai/command'),
        headers: _headers(),
        body: jsonEncode({'instruction': _cmdCtrl.text.trim(), 'history': []}),
      );
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body) as Map<String, dynamic>;
        setState(() {
          _commandReply = data['reply']?.toString() ?? '';
          _cmdCtrl.clear();
        });
      }
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _decideApproval(String id, String decision) async {
    await http.post(
      Uri.parse('$kApiBaseUrl/api/v1/approvals/$id/decide'),
      headers: _headers(),
      body: jsonEncode({'decision': decision}),
    );
    await _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Smiley'),
        backgroundColor: const Color(0xFFF7F6F2),
        actions: [
          IconButton(onPressed: _busy ? null : _refresh, icon: const Icon(Icons.refresh)),
          IconButton(
            onPressed: () async {
              await Supabase.instance.client.auth.signOut();
              if (mounted) Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => const SmileyAuthGate()));
            },
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: _tabIndex == 0
            ? Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  TextField(
                    controller: _cmdCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Ask Smiley...',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(onPressed: _busy ? null : _runCommand, child: const Text('Run Command')),
                  const SizedBox(height: 12),
                  Expanded(child: SingleChildScrollView(child: Text(_commandReply))),
                ],
              )
            : _tabIndex == 1
                ? ListView(
                    children: _tasks
                        .map((t) => Card(
                              child: ListTile(
                                title: Text(t['title']?.toString() ?? ''),
                                subtitle: Text('${t['priority']} • ${t['status']}'),
                              ),
                            ))
                        .toList(),
                  )
                : _tabIndex == 2
                    ? ListView(
                        children: _approvals
                            .map((a) => Card(
                                  child: ListTile(
                                    title: Text(a['title']?.toString() ?? ''),
                                    subtitle: Text(a['description']?.toString() ?? ''),
                                    trailing: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        IconButton(
                                          icon: const Icon(Icons.check, color: Color(0xFF1B4332)),
                                          onPressed: () => _decideApproval(a['id'].toString(), 'approved'),
                                        ),
                                        IconButton(
                                          icon: const Icon(Icons.close, color: Color(0xFF991B1B)),
                                          onPressed: () => _decideApproval(a['id'].toString(), 'rejected'),
                                        ),
                                      ],
                                    ),
                                  ),
                                ))
                            .toList(),
                      )
                    : ListView(
                        children: _units
                            .map((u) => Card(
                                  child: ListTile(
                                    title: Text(u['title']?.toString() ?? ''),
                                    subtitle: Text('Topic ${(u['current_topic_index'] ?? 0) + 1}'),
                                  ),
                                ))
                            .toList(),
                      ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (i) => setState(() => _tabIndex = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.terminal), label: 'Command'),
          NavigationDestination(icon: Icon(Icons.check_circle_outline), label: 'Tasks'),
          NavigationDestination(icon: Icon(Icons.verified_user_outlined), label: 'Approvals'),
          NavigationDestination(icon: Icon(Icons.school_outlined), label: 'Tutor'),
        ],
      ),
    );
  }
}
