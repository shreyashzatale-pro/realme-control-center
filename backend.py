"""ADB helpers. No network services, root access, or phone-side app installation."""
import os, re, shlex, shutil, subprocess, tempfile, time, select, posixpath, ipaddress
from pathlib import Path
from dataclasses import dataclass
from threading import Event

def program(name):
    return shutil.which(name) or next((str(p) for p in (Path('/opt/homebrew/bin')/name, Path('/usr/local/bin')/name) if p.is_file()), name)

ADB = program('adb')
SCRCPY = program('scrcpy')

@dataclass(frozen=True)
class Entry:
    name: str
    folder: bool
    size: int
    modified: int

def safe_remote(path):
    if not path.startswith('/sdcard') or posixpath.normpath(path) != path or not (path == '/sdcard' or path.startswith('/sdcard/')):
        raise ValueError('Only shared phone storage is supported.')
    return path

def remote_join(path, name):
    if not name or name in ('.','..') or '/' in name or '\0' in name:
        raise ValueError('Invalid filename.')
    return safe_remote(path+'/'+name)

def parse_listing(data):
    parts = data.split(b'\0')
    if parts[-1] != b'' or (len(parts)-1)%4:
        raise RuntimeError('Unexpected phone directory response.')
    result = []
    for i in range(0,len(parts)-1,4):
        kind, size, modified, name = parts[i:i+4]
        result.append(Entry(name.decode('utf-8'), kind == b'd', int(size), int(modified)))
    return result

def size_text(size):
    value = float(size)
    for unit in ('B','KB','MB','GB','TB'):
        if value < 1024 or unit == 'TB':
            return f'{int(value)} B' if unit == 'B' else f'{value:.1f} {unit}'
        value /= 1024

def unique_name(name, exists):
    p = Path(name)
    stem, suffix = p.stem, p.suffix
    candidate, counter = name, 2
    while exists(candidate):
        candidate = f'{stem} ({counter}){suffix}'
        counter += 1
    return candidate

def run(args, timeout=12):
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except FileNotFoundError:
        raise RuntimeError(f'{args[0]} is missing. Run Install.command first.')
    except subprocess.TimeoutExpired:
        raise RuntimeError('Connection timed out. Check your phone hotspot and wireless ADB.')
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout).decode(errors='replace').strip() or 'ADB command failed.')
    return p.stdout

def connect(host):
    try:
        if run([ADB,'-s',host,'get-state'],3).strip() == b'device': return
    except RuntimeError: pass
    run([ADB,'connect',host],5)
    if run([ADB,'-s',host,'get-state'],3).strip() != b'device':
        raise RuntimeError('Phone not authorized or not connected.')

def hotspot_gateway(route_output):
    """Parse the macOS default-route gateway; accept only RFC1918 IPv4."""
    match = re.search(rb'^\s*gateway:\s*(\S+)', route_output, re.MULTILINE)
    if not match:
        raise RuntimeError('No IPv4 gateway found. Connect to your Realme hotspot first.')
    try:
        ip = ipaddress.IPv4Address(match.group(1).decode('ascii'))
    except (ValueError, UnicodeError):
        raise RuntimeError('Default gateway is not an IPv4 address. Use Address… instead.')
    private = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
    if not any(ip in ipaddress.IPv4Network(net) for net in private):
        raise RuntimeError('The default gateway is not a private hotspot address. Use Address… instead.')
    return str(ip)

def detect_hotspot():
    """Try just the default gateway; never scan the network."""
    host = hotspot_gateway(run(['/sbin/route', '-n', 'get', 'default'], 3)) + ':5555'
    try:
        connect(host)
        model = run([ADB, '-s', host, 'shell', 'getprop', 'ro.product.model'], 4).decode(errors='replace').strip()
    except RuntimeError as exc:
        raise RuntimeError(f'Gateway {host} was detected, but wireless ADB could not be confirmed. Make sure the Mac is connected to the Realme hotspot. If the phone restarted, initialize ADB over USB once. On another Wi-Fi network use Address… with the phone IP.\n\n{exc}') from exc
    if model.casefold().replace(' ', '') not in ('rmx2030', 'realme5i'):
        raise RuntimeError(f'Gateway {host} did not identify itself as Realme 5i (RMX2030). Detected model: {model or "unknown"}. Use Address… to enter your phone IP.')
    return host

def list_dir(host, path):
    safe_remote(path)
    script = 'cd '+shlex.quote(path)+''' || exit 1
for p in .[!.]* ..?* *; do
  [ -e "$p" ] || continue
  [ -L "$p" ] && continue
  if [ -d "$p" ]; then k=d; elif [ -f "$p" ]; then k=f; else continue; fi
  set -- $(stat -c '%s %Y' "./$p") || continue
  [ "$#" = 2 ] || continue
  printf '%s\\0%s\\0%s\\0%s\\0' "$k" "$1" "$2" "$p"
done'''
    data = run([ADB,'-s',host,'exec-out','sh -c '+shlex.quote(script)],40)
    return parse_listing(data)

def transfer(args, stop: Event, progress, message):
    """Stream ADB output, cancel promptly, and use indeterminate progress when unavailable."""
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    buf = b''
    last = time.monotonic()
    try:
        while True:
            if stop.is_set(): raise RuntimeError('Transfer cancelled.')
            if time.monotonic()-last > 90: raise RuntimeError('No transfer output for 90 seconds. Check connection.')
            ready,_,_ = select.select([proc.stdout],[],[],.25)
            if ready:
                chunk = os.read(proc.stdout.fileno(),4096)
                if chunk:
                    last = time.monotonic()
                    buf = (buf+chunk)[-8192:]
                    pct = re.findall(rb'\[\s*(\d{1,3})%\]',buf)
                    if pct: progress(min(100,int(pct[-1])))
                else: break
            elif proc.poll() is not None: break
        if proc.wait(timeout=5):
            raise RuntimeError(buf.decode(errors='replace').strip() or 'Transfer failed.')
        progress(100)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=2)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
        proc.stdout.close()

def pull_file(host, remote, dest, stop, progress, message):
    safe_remote(remote)
    dest = Path(dest); dest.mkdir(parents=True,exist_ok=True)
    name = posixpath.basename(remote)
    # Place incomplete files in a temporary directory, then publish without overwriting.
    with tempfile.TemporaryDirectory(prefix='.realme-',dir=dest) as tmp:
        part = Path(tmp)/name
        transfer([ADB,'-s',host,'pull',remote,str(part)],stop,progress,message)
        while True:
            final = dest/unique_name(name,lambda n: (dest/n).exists())
            try: os.link(part,final); return final
            except FileExistsError: continue

def push_file(host, local, folder, stop, progress, message):
    local = Path(local); safe_remote(folder)
    import uuid
    # Upload to a unique temporary name, then use an atomic no-clobber hard link if available.
    # Android shared storage typically disallows hard links; toybox mv -n is used instead,
    # followed by checking whether the temporary file remains. No auto-overwriting.
    names = {e.name for e in list_dir(host,folder)}
    name = unique_name(local.name,lambda n:n in names)
    temp = remote_join(folder,'.realme-upload-'+uuid.uuid4().hex)
    try:
        transfer([ADB,'-s',host,'push',str(local),temp],stop,progress,message)
        if stop.is_set(): raise RuntimeError('Transfer cancelled.')
        for _ in range(20):
            target = remote_join(folder,name)
            qtarget=shlex.quote(target); qtemp=shlex.quote(temp)
            cmd = 'if [ -e '+qtarget+' ] || [ -L '+qtarget+' ]; then echo EXISTS; else mv -n '+qtemp+' '+qtarget+' && if [ -e '+qtemp+' ]; then echo EXISTS; else echo OK; fi; fi'
            result = run([ADB,'-s',host,'shell',cmd]).strip()
            if result == b'OK': return target
            if result != b'EXISTS': raise RuntimeError('Could not confirm uploaded file.')
            names.add(name)
            name = unique_name(local.name,lambda n:n in names)
        raise RuntimeError('Too many duplicate names. Try renaming the file.')
    finally:
        try: run([ADB,'-s',host,'shell','rm -f '+shlex.quote(temp)],5)
        except RuntimeError: pass
