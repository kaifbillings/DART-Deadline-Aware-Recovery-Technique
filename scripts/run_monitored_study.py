"""Run a study with read-only five-second Linux temperature/clock telemetry."""
import argparse,json,subprocess,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--telemetry',required=True);args,study_args=p.parse_known_args()
out=Path(args.telemetry)
if out.exists():raise FileExistsError(out)
out.parent.mkdir(parents=True,exist_ok=True)
child=subprocess.Popen([sys.executable,'-m','dart.study',*study_args])
rows=[]
try:
 while True:
  row={'monotonic':time.monotonic(),'perf_counter':time.perf_counter(),'thermal_celsius':{},'device_frequency_hz':{}}
  for z in Path('/sys/class/thermal').glob('thermal_zone*'):
   try:row['thermal_celsius'][(z/'type').read_text().strip()]=int((z/'temp').read_text())/1000
   except (OSError,ValueError):pass
  for z in Path('/sys/class/devfreq').glob('*'):
   try:row['device_frequency_hz'][z.name]=int((z/'cur_freq').read_text())
   except (OSError,ValueError):pass
  rows.append(row)
  out.write_text(json.dumps({'scope':'Five-second read-only samples across this study invocation','samples':rows},indent=2))
  try:code=child.wait(timeout=5);break
  except subprocess.TimeoutExpired:pass
except BaseException:
 child.terminate();child.wait();raise
sys.exit(code)
