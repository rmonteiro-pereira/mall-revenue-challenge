"""CH-4 (communication lane) number layer.

Every figure that appears in the report, the slide or the Power BI page is resolved here from a
file produced by CH-1 (data/processed/*.csv) or CH-2 (reports/*.json). A template token that has no
fact behind it is a hard error, not a blank. That is the whole point: it makes the contract rule
"if there is no file, the number does not exist" impossible to violate by accident.

Standard library only, on purpose. The virtualenv at the repo root belongs to CH-1 and is rewritten
while the other lanes work; this package must never race with it.
"""

__all__ = ["fmt", "sources", "facts", "render"]
