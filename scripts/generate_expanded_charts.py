import pathlib
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
import matplotlib.pyplot as plt
import numpy as np
import os

plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Arial', 'Helvetica']

os.makedirs(str(BASE_DIR / 'reports/charts'), exist_ok=True)

# -------------------------------------------------------------
# CHART 5: Included vs excluded areas (site screening only)
# Suburb-level estimates — NOT verified SAPOL statistics.
# No crime rates are published: there is no verified SAPOL source
# (period + method) in this repo, so areas are shown categorically
# as included in / excluded from the search, with no ranking.
# -------------------------------------------------------------
excluded_areas = [
    'Adelaide CBD (Postcode 5000)',
    'City of Playford (Elizabeth / Davoren Park)',
    'North-West Industrial (Kilburn / Mansfield Park)',
    'City of Salisbury (Salisbury / Paralowie)',
    'South Pocket (Morphett Vale / Hackham)',
]
included_areas = [
    'Campbelltown (Magill / Rostrevor)',
    'Tea Tree Gully (Golden Grove / Greenwith)',
    'City of Unley (Fullarton / Highgate / Malvern)',
    'Charles Sturt Coast (Henley Beach / Grange)',
    'Holdfast Bay Coast (Brighton / Somerton)',
    'City of Mitcham (Belair / Kingswood / Hawthorn)',
    'City of Burnside (Myrtle Bank / Glenunga / Toorak Gdns)',
    'Adelaide Hills (Stirling / Crafers / Aldgate)',
]
areas = excluded_areas + included_areas
colors = ['#b91c1c'] * len(excluded_areas) + ['#047857'] * len(included_areas)

fig, ax = plt.subplots(figsize=(13, 8), dpi=300)
y_pos = np.arange(len(areas))
ax.barh(y_pos, [1] * len(areas), color=colors, alpha=0.9, height=0.68)
ax.set_yticks(y_pos)
ax.set_yticklabels(areas, fontsize=10, fontweight='bold')
ax.set_xticks([])
ax.set_xlabel('Suburb-level estimates — not verified SAPOL statistics\nNo crime rates or safety ranking published',
              fontsize=11, fontweight='bold', labelpad=10)
ax.set_title('Included vs Excluded Areas (Site Screening for 3-Bedroom Family Home Search)\nSuburb-level estimates — not verified SAPOL statistics',
             fontsize=12.5, fontweight='bold', pad=15)
ax.axhline(y=len(excluded_areas) - 0.5, color='#94a3b8', linestyle=':', linewidth=1.5)
for i, name in enumerate(areas):
    tag = 'EXCLUDED FROM SEARCH' if i < len(excluded_areas) else 'INCLUDED IN SEARCH'
    ax.text(0.5, i, tag, va='center', ha='center', fontsize=9, fontweight='bold', color='white')
ax.set_xlim(0, 1)
from matplotlib.patches import Patch
legend_elements = [
    Patch(facecolor='#047857', label='Included in search (site screening)'),
    Patch(facecolor='#b91c1c', label='Excluded from search (site screening)'),
]
ax.legend(handles=legend_elements, loc='lower right', frameon=True, framealpha=0.95, facecolor='white', edgecolor='#e5e7eb', fontsize=9.5)
plt.tight_layout()
chart5_path = str(BASE_DIR / 'reports/charts/chart5_safety_index_comparison.png')
chart5_v2_path = str(BASE_DIR / 'reports/charts/chart5_safety_index_comparison_v2.png')
plt.savefig(chart5_path)
plt.savefig(chart5_v2_path)
plt.close()
print(f'Saved Chart 5: {chart5_path} and {chart5_v2_path}')


# -------------------------------------------------------------
# CHART 6: Greater Adelaide Safe Regions - Value vs Land Size vs Lifestyle Matrix
# -------------------------------------------------------------
regions = [
    'Inner East & South\n(Myrtle Bank/Glenunga)',
    'Western Coastal\n(Henley/Brighton)',
    'Eastern Foothills\n(Magill/Rostrevor)',
    'Adelaide Hills\n(Blackwood/Belair)',
    'North-East Haven\n(Golden Grove)'
]
typical_price = [1.08, 1.05, 0.94, 0.89, 0.78] # in $M
typical_land = [260, 380, 520, 820, 560] # in sqm

fig, ax1 = plt.subplots(figsize=(11, 6), dpi=300)
ax2 = ax1.twinx()

x = np.arange(len(regions))
width = 0.35

rects1 = ax1.bar(x - width/2, typical_price, width, label='Typical Asking Price ($M AUD)', color='#1e3a8a', alpha=0.9)
rects2 = ax2.bar(x + width/2, typical_land, width, label='Median Land Size (m²)', color='#059669', alpha=0.85)

ax1.set_ylabel('Typical Price for 3-Bedroom ($M AUD)', color='#1e3a8a', fontsize=11, fontweight='bold')
ax2.set_ylabel('Median Land Size (m²)', color='#059669', fontsize=11, fontweight='bold')
ax1.set_xticks(x)
ax1.set_xticklabels(regions, fontsize=10, fontweight='bold')
ax1.set_ylim(0.5, 1.3)
ax2.set_ylim(0, 1000)

for rect in rects1:
    h = rect.get_height()
    ax1.annotate(f'${h:.2f}M', xy=(rect.get_x() + rect.get_width()/2, h), xytext=(0, 3),
                 textcoords="offset points", ha='center', va='bottom', fontsize=9, fontweight='bold', color='#1e3a8a')

for rect in rects2:
    h = rect.get_height()
    ax2.annotate(f'{int(h)} m²', xy=(rect.get_x() + rect.get_width()/2, h), xytext=(0, 3),
                 textcoords="offset points", ha='center', va='bottom', fontsize=9, fontweight='bold', color='#059669')

plt.title('Trade-Off Matrix across Safe Greater Adelaide Regions (3-Bedrooms < $1.2M)\n[Location Prestige vs Land Size vs Affordability]', 
          fontsize=12, fontweight='bold', pad=15)

lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper right', frameon=True, facecolor='white', framealpha=0.95)

plt.tight_layout()
chart6_path = str(BASE_DIR / 'reports/charts/chart6_regional_value_matrix.png')
plt.savefig(chart6_path)
plt.close()
print(f'Saved Chart 6: {chart6_path}')
