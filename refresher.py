import asyncio
import os
import sys
from itertools import cycle
from curl_cffi.requests import AsyncSession

# config stuff
INPUT_COOKIES_FILE = "input/cookies.txt"
INPUT_PROXIES_FILE = "input/proxies.txt"
OUTPUT_FILE = "output/cookies.txt"
DEFAULT_TIMEOUT = 10
MAX_RETRIES = 3

# console colors
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    RESET = '\033[0m'

def setup_directories():
    """creates input/output folders if they dont exist"""
    os.makedirs("input", exist_ok=True)
    os.makedirs("output", exist_ok=True)
    
    if not os.path.exists(INPUT_COOKIES_FILE):
        with open(INPUT_COOKIES_FILE, 'w') as f:
            pass
        print(f"{Colors.YELLOW}[!] Created {INPUT_COOKIES_FILE}. Please put your cookies there.{Colors.RESET}")
        sys.exit()
        
    if not os.path.exists(INPUT_PROXIES_FILE):
        with open(INPUT_PROXIES_FILE, 'w') as f:
            pass
        print(f"{Colors.YELLOW}[!] Created {INPUT_PROXIES_FILE}. Please put your proxies there (optional).{Colors.RESET}")

async def append_to_output(file_lock, content):
    """thread safe file writing"""
    async with file_lock:
        with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
            f.write(content + "\n")

async def fetch_session_csrf_token(session, roblosecurity_cookie, retries=MAX_RETRIES):
    """gets csrf token from roblox logout endpoint"""
    for attempt in range(retries):
        try:
            r = await session.post(
                "https://auth.roblox.com/v2/logout",
                headers={
                    "Cookie": f".ROBLOSECURITY={roblosecurity_cookie}",
                    "Origin": "https://www.roblox.com",
                    "Referer": "https://www.roblox.com/",
                },
                timeout=DEFAULT_TIMEOUT,
                allow_redirects=False,
            )
            csrf = r.headers.get("x-csrf-token")
            if csrf:
                return csrf, "Success"
            if attempt < retries - 1:
                await asyncio.sleep(1)
        except Exception as e:
            if attempt == retries - 1:
                return None, str(e)
            await asyncio.sleep(1)
    return None, "Failed to fetch CSRF token"

async def generate_auth_ticket(session, roblosecurity_cookie, csrf, retries=MAX_RETRIES):
    """generates auth ticket using csrf token"""
    for attempt in range(retries):
        try:
            r = await session.post(
                "https://auth.roblox.com/v1/authentication-ticket",
                headers={
                    "x-csrf-token": csrf,
                    "Referer": "https://www.roblox.com/users/1/profile",
                    "Origin": "https://www.roblox.com",
                    "Content-Type": "application/json",
                    "Cookie": f".ROBLOSECURITY={roblosecurity_cookie}",
                },
                timeout=DEFAULT_TIMEOUT,
                json={},
            )
            ticket = r.headers.get("rbx-authentication-ticket")
            if ticket:
                return ticket, "Success"
            
            # sometimes roblox invalidates csrf, check for that
            if "x-csrf-token" in r.headers and r.headers["x-csrf-token"] != csrf:
                return None, "CSRF Invalidated"

            if attempt < retries - 1:
                await asyncio.sleep(1)
        except Exception as e:
            if attempt == retries - 1:
                return None, str(e)
            await asyncio.sleep(1)
    return None, "Failed to generate auth ticket"

async def redeem_auth_ticket(session, auth_ticket, retries=MAX_RETRIES):
    """redeems auth ticket to get new cookie"""
    for attempt in range(retries):
        try:
            r = await session.post(
                "https://auth.roblox.com/v1/authentication-ticket/redeem",
                json={"authenticationTicket": auth_ticket},
                headers={
                    "RBXAuthenticationNegotiation": "1",
                    "Origin": "https://www.roblox.com",
                    "Referer": "https://www.roblox.com/",
                },
                timeout=DEFAULT_TIMEOUT,
            )
            # try cookie jar first
            refreshed_cookie = r.cookies.get(".ROBLOSECURITY")
            
            # fallback to parsing headers if jar is empty (happens sometimes)
            if not refreshed_cookie and "Set-Cookie" in r.headers:
                cookies = r.headers["Set-Cookie"]
                if ".ROBLOSECURITY" in cookies:
                    start = cookies.find(".ROBLOSECURITY=") + len(".ROBLOSECURITY=")
                    end = cookies.find(";", start)
                    if end == -1:
                        end = len(cookies)
                    refreshed_cookie = cookies[start:end]

            if refreshed_cookie:
                return refreshed_cookie, "Success"
            
            if attempt < retries - 1:
                await asyncio.sleep(1)
        except Exception as e:
            if attempt == retries - 1:
                return None, str(e)
            await asyncio.sleep(1)
    return None, "Failed to redeem auth ticket"

async def process_cookie(sem, file_lock, cookie, proxy, index):
    """processes a single cookie through the refresh flow"""
    async with sem:
        cookie = cookie.strip()
        if not cookie:
            return

        proxies = {"http": proxy, "https": proxy} if proxy else None
        masked_cookie = cookie[:15] + "..."
        
        async with AsyncSession(impersonate="chrome", proxies=proxies) as session:
            # step 1: get csrf
            csrf, msg = await fetch_session_csrf_token(session, cookie)
            if not csrf:
                print(f"{Colors.RED}[Fail] {masked_cookie} | CSRF Error: {msg}{Colors.RESET}")
                return

            # step 2: get ticket
            ticket, msg = await generate_auth_ticket(session, cookie, csrf)
            if not ticket:
                print(f"{Colors.RED}[Fail] {masked_cookie} | Ticket Error: {msg}{Colors.RESET}")
                return

            # step 3: redeem and get new cookie
            new_cookie, msg = await redeem_auth_ticket(session, ticket)
            if new_cookie:
                print(f"{Colors.GREEN}[Success] {masked_cookie} -> Refreshed{Colors.RESET}")
                await append_to_output(file_lock, new_cookie)
            else:
                print(f"{Colors.RED}[Fail] {masked_cookie} | Redeem Error: {msg}{Colors.RESET}")

async def main():
    setup_directories()

    # clear output file
    with open(OUTPUT_FILE, 'w') as f:
        f.write("")

    # load cookies
    with open(INPUT_COOKIES_FILE, "r", encoding="utf-8") as f:
        cookies = [line.strip() for line in f if line.strip()]

    # load proxies (optional)
    with open(INPUT_PROXIES_FILE, "r", encoding="utf-8") as f:
        proxies = [line.strip() for line in f if line.strip()]

    if not cookies:
        print(f"{Colors.RED}No cookies found in {INPUT_COOKIES_FILE}{Colors.RESET}")
        return

    print(f"{Colors.YELLOW}Loaded {len(cookies)} cookies and {len(proxies)} proxies.{Colors.RESET}")

    # get thread count from user
    try:
        thread_input = input("Enter amount of threads (concurrent tasks): ")
        max_concurrency = int(thread_input)
    except ValueError:
        print("Invalid number, defaulting to 10.")
        max_concurrency = 10

    sem = asyncio.Semaphore(max_concurrency)
    file_lock = asyncio.Lock()
    tasks = []

    # cycle through proxies if we have less proxies than cookies
    proxy_pool = cycle(proxies) if proxies else cycle([None])

    print(f"{Colors.YELLOW}Starting refresh process...{Colors.RESET}\n")

    for i, cookie in enumerate(cookies):
        proxy = next(proxy_pool)
        task = asyncio.create_task(process_cookie(sem, file_lock, cookie, proxy, i))
        tasks.append(task)

    await asyncio.gather(*tasks)
    print(f"\n{Colors.GREEN}Done! Check {OUTPUT_FILE} for results.{Colors.RESET}")

if __name__ == "__main__":
    try:
        # windows needs this for asyncio
        if sys.platform == 'win32':
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Colors.RED}Stopped by user.{Colors.RESET}")