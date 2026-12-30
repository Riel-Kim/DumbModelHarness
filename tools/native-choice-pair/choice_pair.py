"""Private, optional build-time native choice-pair emitter. No I/O."""
from dataclasses import dataclass
from html import escape
from itertools import product
import json
import re
import unicodedata


class ContractError(ValueError):
    pass


def check(ok, reason):
    if not ok:
        raise ContractError(reason)


def reject_number(_):
    raise ContractError("owner table: numbers and nonstandard constants are not fields of this contract")


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        check(k not in obj, f"duplicate JSON key: {k!r}")
        obj[k] = v
    return obj


def keys(obj, expected, where):
    check(type(obj) is dict and set(obj) == set(expected),
          f"{where}: expected exactly {sorted(expected)}")


def ident(s, where):
    check(type(s) is str and re.fullmatch(r"[a-z][a-z0-9-]{0,47}", s),
          f"{where}: expected an ASCII lowercase ID (1–48 characters)")
    return s


def label(s, where):
    check(type(s) is str and s.strip() and len(s) <= 2048 and
          not re.search(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]", s),
          f"{where}: expected nonblank single-line Unicode text (max 2048)")
    return s


def enlist(obj, low, high, where):
    check(type(obj) is list and low <= len(obj) <= high,
          f"{where}: expected an array of {low}–{high} items")


def inspect_table(t):
    keys(t, ("id", "groups", "resultLabel", "notice", "results"), "table")
    tid = ident(t["id"], "table.id")
    for k in ("resultLabel", "notice"):
        label(t[k], f"{tid}.{k}")
    enlist(t["groups"], 2, 2, f"{tid}.groups")
    axes = {}
    for g in t["groups"]:
        keys(g, ("id", "legend", "options"), f"{tid}.group")
        gid = ident(g["id"], f"{tid}.group.id")
        check(gid not in axes, f"{tid}: duplicate group {gid!r}")
        label(g["legend"], f"{tid}.{gid}.legend")
        enlist(g["options"], 2, 8, f"{tid}.{gid}.options")
        opts = axes[gid] = {}
        for o in g["options"]:
            keys(o, ("id", "label"), f"{gid}.option")
            oid = ident(o["id"], f"{gid}.option.id")
            lbl = label(o["label"], f"{gid}.{oid}.label")
            check(oid not in opts, f"{gid}: duplicate option {oid!r}")
            check(lbl not in opts.values(), f"{gid}: duplicate option label {lbl!r}")
            opts[oid] = lbl
    expected = set(product(*axes.values()))
    enlist(t["results"], 1, 64, f"{tid}.results")
    rows, record_ids = {}, set()
    for row in t["results"]:
        keys(row, ("id", "when", "text"), f"{tid}.result")
        rid = ident(row["id"], f"{tid}.result.id")
        check(rid not in record_ids, f"{tid}: duplicate result identity {rid!r}")
        keys(row["when"], axes, f"{tid}.{rid}.when")
        pair = tuple(ident(row["when"][g], f"{tid}.{rid}.when.{g}") for g in axes)
        check(pair in expected, f"{tid}.{rid}: unknown group-qualified option in {pair!r}")
        check(pair not in rows, f"{tid}: duplicate pair {pair!r}")
        label(row["text"], f"{tid}.{rid}.text")
        rows[pair] = row
        record_ids.add(rid)
    check(set(rows) == expected, f"{tid}: missing pairs {sorted(expected - rows.keys())!r}")
    return rows


@dataclass(frozen=True)
class Fragment:
    html: str
    css: str


class ChoiceDocument:
    """One object per host document; pass only the exact owner-bound fact bytes."""
    def __init__(self, owner_json: bytes):
        check(type(owner_json) is bytes and len(owner_json) <= 262144,
              "owner table: expected up to 256 KiB of UTF-8 JSON bytes")
        try:
            facts = json.loads(owner_json.decode("utf-8"), object_pairs_hook=unique_object,
                               parse_int=reject_number, parse_float=reject_number, parse_constant=reject_number)
        except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ContractError("owner table: invalid UTF-8 JSON document") from exc
        keys(facts, ("tables",), "owner table")
        enlist(facts["tables"], 1, 16, "tables")
        self._tables = {}
        self._used = set()
        self._used_names = set()
        for t in facts["tables"]:
            rows = inspect_table(t)
            tid = t["id"]
            check(tid not in self._tables, f"duplicate table identity: {tid!r}")
            self._tables[tid] = t, rows

    def choice_pair(self, instance_id: str, table_id: str, *, instance_label: str | None = None) -> Fragment:
        ident(instance_id, "instance ID")
        ident(table_id, "table ID")
        check(instance_id not in self._used, f"duplicate instance ID: {instance_id!r}")
        check(table_id in self._tables, f"unknown owner-bound table: {table_id!r}")
        table, rows = self._tables[table_id]
        context = label(instance_label, "explicit instance label")
        def name_key(s):
            # Ignore formatting-only distinctions for collision checks; emitted
            # display/source text is preserved, including legitimate joiners.
            comparable = ''.join(c for c in s if unicodedata.category(c) != 'Cf')
            return unicodedata.normalize("NFC", " ".join(comparable.split()).casefold())
        check(name_key(context), "explicit instance label: empty after whitespace/format folding")
        # Fieldsets and the compound root all have group roles. Reject collisions
        # after concatenation, also across different source tables; no auto suffixes.
        names = [("group", name_key(context)),
                 *(("group", name_key(context + " " + g["legend"])) for g in table["groups"]),
                 ("status", name_key(context + " " + table["resultLabel"]))]
        check(len(names) == len(set(names)) and not self._used_names.intersection(names),
              "duplicate instance context or composed accessible name")
        base = f"cp-{instance_id}"
        ctx_id = f"{base}__context"
        group_ids = [g["id"] for g in table["groups"]]
        def control(g, o):
            return f"{base}__g__{g}__o__{o}"
        html = [f'<div id="{base}" class="cp-pair" role="group" aria-labelledby="{ctx_id}">',
                f'<span id="{ctx_id}" hidden>{escape(context)}</span>']
        for g in table["groups"]:
            gid = g["id"]
            legend_id = f"{base}__g__{gid}__legend"
            html.extend([f'<fieldset class="cp-group" data-group="{gid}" aria-labelledby="{ctx_id} {legend_id}">',
                         f'<legend class="cp-legend" id="{legend_id}">{escape(g["legend"])}</legend>'])
            for opt in g["options"]:
                oid = opt["id"]
                cid = control(gid, oid)
                html.append(f'<label class="cp-option" for="{cid}"><input class="cp-radio" type="radio" '
                            f'name="{base}__g__{gid}" id="{cid}" value="{oid}" required> '
                            f'<span class="cp-option-label">{escape(opt["label"])}</span></label>')
            html.append('</fieldset>')
        html.extend([f'<p class="cp-notice">{escape(table["notice"])}</p>',
                     f'<div class="cp-readback"><span class="cp-result-label" id="{base}__label">'
                     f'{escape(table["resultLabel"])}</span>',
                     f'<div class="cp-status" role="status" aria-atomic="true" aria-labelledby="{ctx_id} {base}__label">'])
        scope = f':where(#{base})'
        css = [f'{scope} :where(.cp-option) {{ display: inline-flex; max-inline-size: 100%; align-items: flex-start; vertical-align: top; }}',
               f'{scope} :where(.cp-option) > :where(.cp-radio) {{ flex: none; }}',
               f'{scope} :where(.cp-option) > :where(.cp-option-label) {{ min-inline-size: 0; word-break: keep-all; overflow-wrap: anywhere; }}',
               f'#{base} > .cp-readback > .cp-status > .cp-result {{ display: none; }}']
        for pair, row in sorted(rows.items()):
            output_id = f'{base}__r__{row["id"]}'
            html.append(f'<p class="cp-result" id="{output_id}">{escape(row["text"])}</p>')
            checked = ''.join(f':has(#{control(g, o)}:checked)' for g, o in zip(group_ids, pair))
            css.append(f'#{base}{checked} > .cp-readback > .cp-status > #{output_id} {{ display: block; }}')
        html.append('</div></div></div>')
        self._used.add(instance_id)
        self._used_names.update(names)
        return Fragment('\n'.join(html) + '\n', '\n'.join(css) + '\n')
