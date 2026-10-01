"""Smoke test for retrieval.py"""
import sys, json
sys.path.insert(0, 'scripts')
from retrieval import DevMindRetriever

r = DevMindRetriever()

# Test list_sources
sources = r.list_sources()
print('=== list_sources ===')
print(f"  total_chunks : {sources['total_chunks']}")
print(f"  by_source    : {sources['by_source']}")
print(f"  repos        : {len(sources['repos'])} items")
print(f"  certificates : {len(sources['certificates'])} items")
print(f"  linkedin     : {len(sources['linkedin'])} items")
print(f"  portfolio    : {len(sources['portfolio'])} items")

# Test search with source filter
print('\n=== search: GenAI certification (source: certificates) ===')
results = r.search('generative AI certification', top_k=3, source_type='certificates')
for res in results:
    print(f"  [{res['score']}] {res['title']} / {res['section']}")

# Test search no filter
print('\n=== search: computer vision crowd safety (all sources) ===')
results = r.search('computer vision crowd safety', top_k=3)
for res in results:
    print(f"  [{res['score']}] {res['source_type']} / {res['title']} / {res['section']}")

# Test bad source_type error handling
print('\n=== search: invalid source_type (should raise ValueError) ===')
try:
    r.search('test', source_type='invalid')
except ValueError as e:
    print(f"  Caught expected ValueError: {e}")
