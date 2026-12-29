import io
import resource
import time
import sys
from app import app

n=int(sys.argv[1])
from pilot import source
excel="xlsx" in sys.argv
ext=".xlsx" if excel else ".csv"
a,b=source(n,0,excel),source(n,1,excel)
start=time.perf_counter()
res=app.test_client().post("/",base_url="http://127.0.0.1:18768",headers={"Origin":"http://127.0.0.1:18768"},data={
    "before":(io.BytesIO(a),"a"+ext),"after":(io.BytesIO(b),"b"+ext),
    "0":"0","1":"0","key":"id","control":"amount","tol_amount":"0",
    "fmt0_amount":"ru","fmt1_amount":"ru","fmt0_day":"dmy","fmt1_day":"dmy"})
assert res.status_code==200 and f"Результаты · {2*n+2}" in res.text, res.status_code
from app import latest
print(len(next(iter(latest.values()))[2]),n,len(a),len(res.data),round(time.perf_counter()-start,3),resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
