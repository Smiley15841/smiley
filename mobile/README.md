# Smiley Mobile (Flutter)

Companion mobile app for Smiley using the *Paper, Ink & Forest* palette, Supabase Auth, and the FastAPI `/api/v1/*` backend.

## Run Locally

```powershell
cd C:\Users\SKYLAND\.gemini\antigravity\scratch\smiley\mobile
flutter pub get
flutter run --dart-define=SUPABASE_URL=https://your-project.supabase.co --dart-define=SUPABASE_PUBLISHABLE_KEY=your-key --dart-define=API_BASE_URL=http://10.0.2.2:8000
```
