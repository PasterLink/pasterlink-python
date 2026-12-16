"""Summarise the views on your pastes over the last 30 days."""

from pasterlink import PasterLink

client = PasterLink()
report = client.get_analytics("30days")

print(f"{report.date_range.start} to {report.date_range.end}")
print(f"{report.views} views, {report.unique_visitors} unique visitors")
busiest = max(report.daily, key=lambda day: day.views, default=None)
if busiest and busiest.views:
    print(f"Busiest day: {busiest.date} ({busiest.views} views)")
for country in report.countries[:5]:
    print(f"  {country.country_code}  {country.views:>6}  {country.country}")
