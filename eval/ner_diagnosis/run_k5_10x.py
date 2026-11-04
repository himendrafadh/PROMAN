import subprocess
import sys
import re
import json

results = []

for i in range(1, 11):
    print(f"\n=======================================================")
    print(f"RUN {i}/10: Running test_k5_systematic_restoration...")
    print(f"=======================================================")
    
    cmd = [
        sys.executable, "-m", "pytest", "tests/test_extension.py",
        "-k", "test_k5_systematic_restoration",
        "-s", "-v", "--timeout=180"
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = proc.stdout + "\n" + proc.stderr
    
    # Extract Reflect Mode
    reflect_m = re.search(r"K5 REFLECT MODE.*?\n\s+Pembilang:\s+(\d+)\s*\n\s+Penyebut\s*:\s+(\d+)", out)
    reflect_num = int(reflect_m.group(1)) if reflect_m else None
    reflect_den = int(reflect_m.group(2)) if reflect_m else None
    
    # Extract Nakal Mode
    nakal_m = re.search(r"K5 NAKAL MODE.*?\n\s+Pembilang:\s+(\d+)\s*\n\s+Penyebut\s*:\s+(\d+)", out)
    nakal_num = int(nakal_m.group(1)) if nakal_m else None
    nakal_den = int(nakal_m.group(2)) if nakal_m else None
    
    # Extract categories
    cat_matches = re.findall(r"-\s+([a-z_]+)\s+:\s+(\d+)/\s*(\d+)\s+\(([\d.]+)%\)\s+\|\s+Gagal:\s+(\d+)", out)
    cat_dict = {}
    for cat, num, den, pct, fail in cat_matches:
        cat_dict[cat] = {
            "num": int(num),
            "den": int(den),
            "pct": float(pct),
            "fail": int(fail)
        }
        
    passed = "1 passed" in out
    
    run_record = {
        "run": i,
        "passed": passed,
        "reflect": {"num": reflect_num, "den": reflect_den, "pct": (reflect_num/reflect_den*100) if reflect_den else None},
        "nakal": {"num": nakal_num, "den": nakal_den, "pct": (nakal_num/nakal_den*100) if nakal_den else None},
        "categories": cat_dict
    }
    results.append(run_record)
    print(f"Run {i}: Passed={passed}, Reflect={reflect_num}/{reflect_den}, Nakal={nakal_num}/{nakal_den}")

out_path = "reports/k5_10x_runs_results.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)
print(f"\nAll 10 runs completed. Saved to {out_path}")
