"""Builds the Sidedesk APK with only the Android build tools (no Gradle, no Android Studio).

    python build_apk.py --sdk C:/Android/sdk          (or set ANDROID_HOME)

Needs: a JDK (javac, keytool), and in the SDK one platforms/android-XX and one build-tools/YY.
Signs with android/sidedesk.keystore, created on first use (keep it: updates must be signed with the same key).
"""
import argparse, glob, os, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, 'app', 'src', 'main')
OUT = os.path.join(HERE, 'build')
WIN = os.name == 'nt'


def latest(pattern, needs):
    """The newest folder matching pattern that contains the file needs (numbers compared as numbers)."""
    def key(p):
        return [(0, int(x), '') if x.isdigit() else (1, 0, x) for x in re.split(r'[-.]', os.path.basename(p))]
    found = sorted((p for p in glob.glob(pattern) if glob.glob(os.path.join(p, needs))), key=key)
    if not found:
        sys.exit(f'not found: {os.path.join(pattern, needs)}')
    return found[-1]


def jdk(tool):
    """A JDK program: from PATH, JAVA_HOME or the usual install folders."""
    exe = tool + ('.exe' if WIN else '')
    found = shutil.which(tool)
    if found:
        return found
    for base in filter(None, [os.environ.get('JAVA_HOME')] + sorted(glob.glob(r'C:\Program Files\*\jdk*')) + sorted(glob.glob(r'C:\Program Files\Java\*'))):
        p = os.path.join(base, 'bin', exe)
        if os.path.exists(p):
            return p
    sys.exit(f'{tool} not found: install a JDK (17 or newer) or set JAVA_HOME')


def run(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'FAILED: {" ".join(map(str, cmd))[:300]}\n{r.stdout}\n{r.stderr}')
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sdk', default=os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT'))
    ap.add_argument('--keystore', default=os.path.join(HERE, 'sidedesk.keystore'))
    ap.add_argument('--storepass', default=os.environ.get('SIDEDESK_STOREPASS', 'sidedesk'))
    a = ap.parse_args()
    if not a.sdk:
        sys.exit('Pass --sdk or set ANDROID_HOME')
    jar = os.path.join(latest(os.path.join(a.sdk, 'platforms', 'android-*'), 'android.jar'), 'android.jar')
    bt = latest(os.path.join(a.sdk, 'build-tools', '*'), 'aapt2*')
    print('using', jar, bt)
    ext = '.exe' if WIN else ''
    aapt2, zipalign = os.path.join(bt, 'aapt2' + ext), os.path.join(bt, 'zipalign' + ext)
    d8 = os.path.join(bt, 'd8.bat' if WIN else 'd8')
    apksigner = os.path.join(bt, 'apksigner.bat' if WIN else 'apksigner')

    shutil.rmtree(OUT, ignore_errors=True)
    for d in ('res', 'gen', 'classes', 'dex'):
        os.makedirs(os.path.join(OUT, d))

    print('resources…')
    run(aapt2, 'compile', '--dir', os.path.join(APP, 'res'), '-o', os.path.join(OUT, 'res', 'res.zip'))
    raw = os.path.join(OUT, 'raw.apk')
    run(aapt2, 'link', '-I', jar, '--manifest', os.path.join(APP, 'AndroidManifest.xml'), '-A', os.path.join(APP, 'assets'),
        '--java', os.path.join(OUT, 'gen'), '-o', raw, os.path.join(OUT, 'res', 'res.zip'))

    print('java…')
    src = glob.glob(os.path.join(APP, 'java', '**', '*.java'), recursive=True) + glob.glob(os.path.join(OUT, 'gen', '**', '*.java'), recursive=True)
    run(jdk('javac'), '-nowarn', '-encoding', 'UTF-8', '--release', '11',
        '-cp', jar, '-d', os.path.join(OUT, 'classes'), *src)

    print('dex…')
    classes = glob.glob(os.path.join(OUT, 'classes', '**', '*.class'), recursive=True)
    run(d8, '--release', '--min-api', '26', '--lib', jar, '--output', os.path.join(OUT, 'dex'), *classes)

    print('package…')
    shutil.copy(raw, os.path.join(OUT, 'unsigned.apk'))
    with zipfile.ZipFile(os.path.join(OUT, 'unsigned.apk'), 'a') as z:
        z.write(os.path.join(OUT, 'dex', 'classes.dex'), 'classes.dex')
    aligned = os.path.join(OUT, 'aligned.apk')
    run(zipalign, '-f', '-p', '4', os.path.join(OUT, 'unsigned.apk'), aligned)

    if not os.path.exists(a.keystore):
        print('creating the signing key (keep this file safe)…')
        run(jdk('keytool'), '-genkeypair', '-keystore', a.keystore, '-storepass', a.storepass, '-keypass', a.storepass, '-alias', 'sidedesk',
            '-keyalg', 'RSA', '-keysize', '3072', '-validity', '10000', '-dname', 'CN=Sidedesk')
    final = os.path.join(OUT, 'sidedesk.apk')
    run(apksigner, 'sign', '--ks', a.keystore, '--ks-pass', 'pass:' + a.storepass, '--ks-key-alias', 'sidedesk', '--out', final, aligned)
    print('done:', final, os.path.getsize(final) // 1024, 'KB')


if __name__ == '__main__':
    main()
