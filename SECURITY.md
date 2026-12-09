# Security & Privacy

This project is designed to keep user data local.

## Never commit these files

```text
config.json
.env
logs/
runtime/
.venv/
```

`config.json` contains your DeepSeek API key. It is listed in `.gitignore`.

## What leaves the machine

Only the OCR text of the captured screen is sent to the configured API endpoint
(default: `https://api.deepseek.com`). Screenshots are not uploaded.

## Reporting a problem

Please open a GitHub issue without including API keys, screenshots of private
accounts, or other personal information. Revoke any key that may have been
exposed in the DeepSeek console immediately.

## API key handling

- The key is stored in plain text in the local `config.json` so the app can run
  without a separate credential manager.
- The app does not log the key.
- The key is only sent in the `Authorization` header to the configured API base
  URL.
