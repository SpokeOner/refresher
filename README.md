# Roblox Cookie Refresher

Simple tool to refresh Roblox `.ROBLOSECURITY` cookies. Made for educational purposes.

## Features

- Async/await for fast processing
- Proxy support (optional)
- Multi-threading with configurable concurrency
- Color-coded console output
- Automatic retry logic

## Requirements

- Python 3.8+
- `curl_cffi` library

## Installation

1. Clone this repo or download the files
2. Install dependencies:
```bash
pip install curl-cffi
```

Or use the requirements file:
```bash
pip install -r requirements.txt
```

## Usage

1. Put your cookies in `input/cookies.txt` (one per line)
2. Optionally add proxies to `input/proxies.txt` (one per line, format: `http://ip:port` or `http://user:pass@ip:port`)
3. Run the script:
```bash
python refresher.py
```
4. Enter the number of concurrent threads when prompted
5. Check `output/cookies.txt` for refreshed cookies

## How It Works

The script refreshes cookies by:
1. Getting a CSRF token from Roblox's logout endpoint
2. Generating an authentication ticket
3. Redeeming the ticket to get a new cookie

## Notes

- Cookies are masked in console output for security
- Failed cookies are logged but not saved
- Proxies are cycled if you have fewer proxies than cookies
- Windows users: the script handles asyncio event loop automatically

## Disclaimer

This tool is for educational purposes only. Use responsibly and in accordance with Roblox's Terms of Service.

