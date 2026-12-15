"""Generate synthetic Northwind Retail data (fictional). Seeded for reproducibility."""
import csv, random, datetime as dt, json, os
random.seed(7)
OUT = os.path.join(os.path.dirname(__file__), "..", "data")
first = "Ava Ben Chloe Dev Ella Finn Gia Hugo Ivy Jay Kara Leo Mia Noah Owen Pia Quinn Ravi Sara Tom".split()
last = "Adams Brooks Chen Diaz Evans Fox Gupta Hill Ito Jones Khan Lee Moore Nair Ortiz Park Reyes Shah Tran Vega".split()
tiers = ["Standard"]*6 + ["Silver"]*3 + ["Gold"]
prods = [("SKU-1001","Lavender body mist",14.5,False),("SKU-1002","Cedar candle 3-wick",26.0,False),
         ("SKU-1003","Shea hand cream",9.0,False),("SKU-1004","Holiday gift set",48.0,True),
         ("SKU-1005","Citrus shower gel",11.0,False),("SKU-1006","Wall diffuser",18.0,False),
         ("SKU-1007","Clearance candle",7.0,True)]
cust=[]
for i in range(60):
    cust.append(dict(customernumber=f"CUST-{10001+i}", fullname=f"{random.choice(first)} {random.choice(last)}",
        email=f"customer{10001+i}@example.com", loyaltytier=random.choice(tiers)))
orders, lines, cases, refunds, logs = [], [], [], [], []
start = dt.date(2026,9,1)
for n in range(240):
    c = random.choice(cust); d = start + dt.timedelta(days=random.randint(0,84))
    status = random.choices(["Placed","Shipped","Delivered","Returned","Cancelled"],[8,15,65,8,4])[0]
    on = f"ORD-{100001+n}"; tot = 0
    for _ in range(random.randint(1,3)):
        p = random.choice(prods); q = random.randint(1,3); tot += p[2]*q
        lines.append(dict(ordernumber=on, sku=p[0], productname=p[1], quantity=q, unitprice=p[2], finalsale=p[3]))
    deliv = (d+dt.timedelta(days=random.randint(2,6))).isoformat() if status in("Delivered","Returned") else ""
    orders.append(dict(ordernumber=on, customernumber=c["customernumber"], orderdate=d.isoformat(), status=status,
        channel=random.choice(["Online","Online","Store","Phone"]), total=round(tot,2),
        trackingnumber=f"1Z{random.randint(10**9,10**10-1)}" if status!="Placed" else "", deliverydate=deliv))
cats = ["Order status","Refund","Complaint","Product question","Other"]
reasons = ["Damaged","Wrong item","Late delivery","Changed mind","Other"]
for k in range(140):
    o = random.choice(orders); cat = random.choices(cats,[35,25,20,15,5])[0]
    day = dt.date.fromisoformat(o["orderdate"]) + dt.timedelta(days=random.randint(1,20))
    resolved = random.random() < (0.8 if cat in ("Order status","Product question") else 0.55)
    cid = f"CONV-{5000+k}"
    cases.append(dict(caseid=f"CAS-{2000+k}", ordernumber=o["ordernumber"], customernumber=o["customernumber"],
        category=cat, sentiment=random.choices(["Positive","Neutral","Negative"],[2,5,3] if cat!="Complaint" else [1,3,6])[0],
        createdon=day.isoformat(), createdbyagent=True, conversationid=cid))
    logs.append(dict(conversationid=cid, date=day.isoformat(), topic=cat, resolved=resolved, escalated=not resolved,
        durationseconds=random.randint(60,600), injectionblocked=random.random()<0.03, csat=random.choice([3,4,4,5,5,2])))
    if cat=="Refund":
        amt = round(min(o["total"], random.choice([o["total"], o["total"]/2, 15.0])),2)
        st = random.choices(["Approved","Rejected","Pending approval","Paid"],[4,1,1,4])[0] if amt>100 else random.choice(["Approved","Paid"])
        refunds.append(dict(refundid=f"RFD-{3000+len(refunds)}", ordernumber=o["ordernumber"], caseid=f"CAS-{2000+k}",
            amount=amt, reason=random.choice(reasons), status=st, needsapproval=amt>100, createdon=day.isoformat()))
def w(name, rows):
    with open(os.path.join(OUT,name),"w",newline="") as f:
        wr=csv.DictWriter(f, rows[0].keys()); wr.writeheader(); wr.writerows(rows)
for n,r in [("customers.csv",cust),("orders.csv",orders),("orderlines.csv",lines),("cases.csv",cases),
            ("refunds.csv",refunds),("conversation_log.csv",logs)]: w(n,r)
print({n:len(r) for n,r in [("customers",cust),("orders",orders),("lines",lines),("cases",cases),("refunds",refunds),("logs",logs)]})
