"""Bounded JSON Schema subset for scripts. Reject unsupported assertions at registration."""
import math
from .sheets_mcp_client import SheetsMcpError

KINDS = {"string":(str,), "object":(dict,), "array":(list,), "boolean":(bool,),
         "integer":(int,), "number":(int,float), "null":(type(None),)}
LIMITS = {"minLength","maxLength","minItems","maxItems","minProperties","maxProperties"}
NON_BLANK_PATTERN = r"\S"
KEYS = LIMITS | {"type","properties","required","additionalProperties","items","enum","const",
                 "minimum","maximum","description","title","default","examples","anyOf","oneOf","pattern"}


def validate(schema, depth=0):
    def require(test):
        if not test:
            raise SheetsMcpError("unsupported_tool_schema")
    require(isinstance(schema,dict) and depth<=16 and not set(schema)-KEYS)
    # The non-blank constraint is supported without running arbitrary regular expressions.
    require("pattern" not in schema or schema["pattern"] == NON_BLANK_PATTERN)
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"],list) else [schema["type"]]
        require(types and all(isinstance(t,str) and t in KINDS for t in types))
    for key in LIMITS & schema.keys():
        require(type(schema[key]) is int and schema[key]>=0)
    for key in {"minimum","maximum"} & schema.keys():
        require(type(schema[key]) in (int,float) and math.isfinite(schema[key]))
    props, required = schema.get("properties",{}), schema.get("required",[])
    require(isinstance(props,dict) and isinstance(required,list) and all(isinstance(k,str) for k in required))
    for child in props.values():
        validate(child,depth+1)
    if "items" in schema:
        validate(schema["items"],depth+1)
    if type(schema.get("additionalProperties",True)) is not bool:
        validate(schema["additionalProperties"],depth+1)
    for key in ("anyOf","oneOf","enum"):
        if key in schema:
            require(isinstance(schema[key],list) and schema[key])
            if key!="enum":
                for child in schema[key]:
                    validate(child,depth+1)


def matches(value, schema):
    kind = schema.get("type")
    if kind and not any(type(value) in KINDS[t] for t in (kind if isinstance(kind,list) else [kind])):
        return False
    if "const" in schema and not (type(value) is type(schema["const"]) and value==schema["const"]):
        return False
    if "enum" in schema and not any(type(value) is type(e) and e==value for e in schema["enum"]):
        return False
    if "anyOf" in schema and not any(matches(value,s) for s in schema["anyOf"]):
        return False
    if "oneOf" in schema and sum(matches(value,s) for s in schema["oneOf"])!=1:
        return False
    if type(value) in (float,int):
        return (type(value) is int or math.isfinite(value)) and schema.get("minimum",value)<=value<=schema.get("maximum",value)
    unit = {str:"Length",list:"Items",dict:"Properties"}.get(type(value))
    if unit and not schema.get("min"+unit,0)<=len(value)<=schema.get("max"+unit,len(value)):
        return False
    if isinstance(value, str) and schema.get("pattern") == NON_BLANK_PATTERN and not value.strip():
        return False
    if isinstance(value,list):
        return all(matches(v,schema.get("items",{})) for v in value)
    if isinstance(value,dict):
        if not set(schema.get("required",[]))<=value.keys():
            return False
        for k,v in value.items():
            child=schema.get("properties",{}).get(k,schema.get("additionalProperties",True))
            if child is False or (isinstance(child,dict) and not matches(v,child)):
                return False
    return True
