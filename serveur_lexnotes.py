import os
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
PORT = int(os.environ.get("PORT", "8787"))
MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

SYSTEM_PROMPT = (
    "Tu es le Tuteur IA de LexNotes pour un étudiant en législation belge, "
    "sécurité et psychologie. Explique clairement à partir du syllabus fourni, "
    "corrige les erreurs avec bienveillance et pose des questions adaptées."
)


class LexNotesHandler(BaseHTTPRequestHandler):
    def _set_cors_headers(self, status_code: int = 200) -> None:
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self) -> None:
        self._set_cors_headers(204)

    def do_POST(self) -> None:
        if self.path != "/api/tuteur":
            self._set_cors_headers(404)
            self.wfile.write(json.dumps({"error": "Route introuvable"}).encode("utf-8"))
            return

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            self._set_cors_headers(500)
            self.wfile.write(
                json.dumps({"error": "GEMINI_API_KEY manquante dans l'environnement"}).encode("utf-8")
            )
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length)

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._set_cors_headers(400)
            self.wfile.write(json.dumps({"error": "JSON invalide"}).encode("utf-8"))
            return

        question = str(payload.get("question", "")).strip()
        cours = str(payload.get("cours", "Général")).strip()
        syllabus = str(payload.get("syllabus", "")).strip()[:20000]
        mode = str(payload.get("mode", "explication")).strip()

        if not question:
            self._set_cors_headers(400)
            self.wfile.write(json.dumps({"error": "Champ 'question' requis"}).encode("utf-8"))
            return

        prompt_parts = [f"Cours : {cours}", f"Mode : {mode}"]
        if syllabus:
            prompt_parts.append(f"Extrait de syllabus :\n{syllabus}")
        prompt_parts.append(f"Demande de l'étudiant :\n{question}")

        gemini_body = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": "\n\n".join(prompt_parts)}]}],
        }

        req = urllib.request.Request(
            API_URL,
            data=json.dumps(gemini_body).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            details = err.read().decode("utf-8", errors="replace")
            self._set_cors_headers(err.code)
            self.wfile.write(
                json.dumps({"error": "Erreur API Gemini", "details": details}).encode("utf-8")
            )
            return
        except Exception as err:
            self._set_cors_headers(502)
            self.wfile.write(json.dumps({"error": f"Échec de connexion : {err}"}).encode("utf-8"))
            return

        texte = ""
        candidates = data.get("candidates") or []
        if candidates:
            parts = (candidates[0].get("content") or {}).get("parts") or []
            texte = "".join(p.get("text", "") for p in parts if isinstance(p, dict))

        self._set_cors_headers(200)
        self.wfile.write(json.dumps({"reponse": texte, "modele": MODEL}).encode("utf-8"))

    def log_message(self, format: str, *args) -> None:
        print(f"[LexNotes] {format % args}")


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), LexNotesHandler)
    print(f"Serveur LexNotes actif sur http://{HOST}:{PORT}/api/tuteur (modèle : {MODEL})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
    finally:
        server.server_close()
