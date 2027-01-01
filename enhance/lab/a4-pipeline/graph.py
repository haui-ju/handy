import sys
from pathlib import Path
from enhancer.grading import schema, build_graph
fs = schema.load_filters(Path("filtros"))
g = [f for f in fs.filters if "invierno" in str(getattr(f,'id',getattr(f,'name','')))] or fs.filters
print(type(fs.filters), file=sys.stderr)
