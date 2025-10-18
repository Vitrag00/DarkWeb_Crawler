import pandas as pd
from datetime import datetime

input_file = input("Enter results JSON file (default: results.json): ").strip() or "results.json"

data = pd.read_json(input_file)

def compliance(row):
    tags = []
    for k in row['matched_keywords']:
        if any(x in k.lower() for x in ['email', 'name', 'address']): tags.append("GDPR")
        if any(x in k.lower() for x in ['ssn', 'medical', 'health']): tags.append("HIPAA")
        if any(x in k.lower() for x in ['password', 'admin']): tags.append("ISO 27001, SOC 2")
    return ", ".join(set(tags))

data['compliance'] = data.apply(compliance, axis=1)
data['summary'] = data.apply(lambda r: f"Match: {','.join(r['matched_keywords'])}; Snippet: {','.join(r['snippets'])}", axis=1)

now = datetime.now().strftime("%Y-%m-%d_%H-%M")
outfile = f"reports/customer_report_{now}.html"

data.to_html(outfile, index=False, escape=False)
print(f"Report written to {outfile}")
