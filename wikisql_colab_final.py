# ================================================================
#  salesforce/WikiSQL 공식 오픈소스 실행 코드
#  논문: Seq2SQL (Zhong et al., 2017) — arXiv:1709.00103
#  GitHub: https://github.com/salesforce/WikiSQL
#  실행환경: Google Colab (셀 순서대로 복붙)
# ================================================================


# ── 셀 1: 오픈소스 클론 및 환경 설치 ────────────────────────
import os, shutil
if os.path.exists('/content/WikiSQL'):
    shutil.rmtree('/content/WikiSQL')

!git clone https://github.com/salesforce/WikiSQL.git
%cd /content/WikiSQL
!pip install -r requirements.txt -q
!tar xvjf data.tar.bz2 2>&1 | tail -5
print("✅ 설치 및 데이터 준비 완료")


# ── 셀 2: 공식 라이브러리 로드 ──────────────────────────────
import sys
sys.path.insert(0, '/content/WikiSQL')

import json
from lib.query import Query
from lib.dbengine import DBEngine

print("✅ 라이브러리 로드 완료")
print(f"   Query.agg_ops  : {Query.agg_ops}")
print(f"   Query.cond_ops : {Query.cond_ops}")


# ── 셀 3: 데이터셋 구조 탐색 ────────────────────────────────
with open('/content/WikiSQL/data/dev.jsonl') as f:
    dev_data = [json.loads(line) for line in f]

with open('/content/WikiSQL/data/dev.tables.jsonl') as f:
    tables = {d['id']: d for d in (json.loads(line) for line in f)}

print(f"✅ Dev 데이터 로드 완료: {len(dev_data):,}개 예제")
print(f"   테이블 수: {len(tables):,}개\n")

ex  = dev_data[0]
tbl = tables[ex['table_id']]
print("[ 예제 #1 상세 ]")
print(f"  질문     : {ex['question']}")
print(f"  테이블   : {tbl.get('caption','N/A')}")
print(f"  열 이름  : {tbl['header']}")
print(f"  SQL 구조 : {ex['sql']}")
print(f"    sel → '{tbl['header'][ex['sql']['sel']]}'")
print(f"    agg → '{Query.agg_ops[ex['sql']['agg']]}'")
print(f"    conds → {ex['sql']['conds']}")


# ── 셀 4: SQL 문자열 자동 생성 ──────────────────────────────
def query_to_sql(q, headers):
    """Query 객체를 SQL 문자열로 변환 (to_sql 대체)"""
    agg = Query.agg_ops[q.agg_index]
    col = headers[q.sel_index]
    if agg:
        select = f"SELECT {agg}({col}) FROM table"
    else:
        select = f"SELECT {col} FROM table"
    conds = []
    for col_idx, op_idx, val in q.conditions:
        conds.append(f"{headers[col_idx]} {Query.cond_ops[op_idx]} '{val}'")
    if conds:
        return select + " WHERE " + " AND ".join(conds)
    return select

print("[ SQL 문자열 생성 결과 ]")
print("=" * 60)
for i, ex in enumerate(dev_data[:8]):
    tbl = tables[ex['table_id']]
    q   = Query.from_dict(ex['sql'], tbl['header'])
    sql = query_to_sql(q, tbl['header'])
    print(f"Q{i+1}. {ex['question']}")
    print(f"     {sql}\n")


# ── 셀 5: 실제 DB 실행 및 결과 확인 ────────────────────────
engine = DBEngine('/content/WikiSQL/data/dev.db')

print("[ 실제 DB 실행 결과 ]")
print("=" * 60)
for i, ex in enumerate(dev_data[:5]):
    tbl   = tables[ex['table_id']]
    query = Query.from_dict(ex['sql'], tbl['header'])
    try:
        result = engine.execute_query(ex['table_id'], query, lower=True)
        sql    = query_to_sql(query, tbl['header'])
        print(f"Q{i+1}. {ex['question']}")
        print(f"     SQL  : {sql}")
        print(f"     결과 : {result}\n")
    except Exception as e:
        print(f"Q{i+1}. 오류: {e}\n")


# ── 셀 6: 데이터셋 통계 분석 및 시각화 ─────────────────────
from collections import Counter
import matplotlib.pyplot as plt
import numpy as np

agg_counter  = Counter(ex['sql']['agg'] for ex in dev_data)
cond_counter = Counter(len(ex['sql']['conds']) for ex in dev_data)
op_counter   = Counter(
    Query.cond_ops[c[1]]
    for ex in dev_data
    for c in ex['sql']['conds']
)

print(f"[ Dev 데이터 통계 — 총 {len(dev_data):,}개 ]\n")
print("AGG 분포:")
for idx, cnt in sorted(agg_counter.items()):
    print(f"  {Query.agg_ops[idx] or '없음':6s}: {cnt:5d}개")
print("\nWHERE 조건 개수:")
for n, cnt in sorted(cond_counter.items()):
    print(f"  조건 {n}개: {cnt:5d}개")
print("\n연산자 분포:")
for op, cnt in op_counter.most_common():
    print(f"  {op}: {cnt:5d}개")

fig, axes = plt.subplots(1, 3, figsize=(14, 4))
fig.suptitle('WikiSQL Dev Set Statistics', fontsize=13)
axes[0].bar([Query.agg_ops[i] or 'None' for i in sorted(agg_counter)],
            [agg_counter[i] for i in sorted(agg_counter)], color='steelblue')
axes[0].set_title('AGG Function Distribution')
axes[1].bar([str(k) for k in sorted(cond_counter)],
            [cond_counter[k] for k in sorted(cond_counter)], color='darkorange')
axes[1].set_title('WHERE Condition Count')
axes[2].bar(list(op_counter.keys()), list(op_counter.values()), color='green')
axes[2].set_title('Condition Operator Distribution')
plt.tight_layout()
plt.show()
print("✅ 통계 시각화 완료")


# ── 셀 7: 공식 evaluate.py 실행 ─────────────────────────────
import os, json

pred_path = '/content/WikiSQL/data/pred_oracle.jsonl'
with open('/content/WikiSQL/data/dev.jsonl') as fin, \
     open(pred_path, 'w') as fout:
    for line in fin:
        ex = json.loads(line)
        pred = {
            "query": ex['sql'],
            "error": None
        }
        fout.write(json.dumps(pred) + '\n')

print("✅ pred 파일 생성 완료")

result = os.popen(
    "cd /content/WikiSQL && python evaluate.py "
    "data/dev.jsonl data/dev.db "
    f"{pred_path}"
).read()
print("[ 공식 evaluate.py 결과 ]")
print(result)


# ── 셀 8: 논문 성능 비교 시각화 ─────────────────────────────
models = ['Seq2Seq\nbaseline', 'Aug.Ptr\nNetwork',
          'Seq2SQL\n(no RL)', 'Seq2SQL\n(RL)']
lf_acc = [23.4, 26.0, 42.3, 48.3]
ex_acc = [35.9, 37.0, 53.0, 59.4]

x = np.arange(len(models))
w = 0.35
fig, ax = plt.subplots(figsize=(10, 6))
b1 = ax.bar(x - w/2, lf_acc, w, label='Logical Form Acc.', color='#2E75B6', alpha=0.85)
b2 = ax.bar(x + w/2, ex_acc, w, label='Execution Acc.',    color='#ED7D31', alpha=0.85)
for b in list(b1) + list(b2):
    ax.text(b.get_x()+b.get_width()/2, b.get_height()+0.5,
            f'{b.get_height()}%', ha='center', fontsize=10, fontweight='bold')
ax.set_title('Seq2SQL Performance Comparison (WikiSQL Test Set)\nZhong et al. 2017',
             fontsize=13)
ax.set_xticks(x)
ax.set_xticklabels(models)
ax.set_ylim(0, 70)
ax.legend()
ax.grid(axis='y', alpha=0.3)
plt.tight_layout()
plt.show()
print("✅ 성능 비교 그래프 완료")
print(f"   RL 적용 효과: LF {42.3}% → {48.3}% / Exec {53.0}% → {59.4}%")
