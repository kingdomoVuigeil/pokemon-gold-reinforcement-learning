import os,msvcrt
from v2.common import CAMPAIGN

class ExperimentLock:
    def __enter__(self):
        CAMPAIGN.mkdir(parents=True,exist_ok=True)
        self.handle=(CAMPAIGN/'experiment.lock').open('a+b')
        if os.fstat(self.handle.fileno()).st_size==0:self.handle.write(b'0');self.handle.flush()
        self.handle.seek(0)
        try:msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            self.handle.close();raise RuntimeError('Another Gold v2 job owns the lock; no duplicate job started')
        # The overnight process has its own legacy lock. Do not overlap it.
        import subprocess,json
        script="Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python' -and $_.CommandLine -match '(overnight\\.py|experiment\\.py.*train)' } | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
        active=subprocess.run(['powershell','-NoProfile','-Command',script],capture_output=True,text=True,
                              creationflags=subprocess.CREATE_NO_WINDOW,check=True).stdout.strip()
        if active:
            self.__exit__(None,None,None);raise RuntimeError('A legacy Gold trainer/supervisor is still running: '+active)
        return self
    def __exit__(self,*exc):
        self.handle.seek(0);msvcrt.locking(self.handle.fileno(),msvcrt.LK_UNLCK,1);self.handle.close()
