import base64
import json
from pathlib import Path
import os
from unittest.mock import patch
import subprocess
import sys
import unittest
from harness import portable

ROOT=Path(__file__).resolve().parents[1]
def encoded(d): return json.dumps(d,ensure_ascii=True).encode("ascii")

class PortableTests(unittest.TestCase):
    def setUp(self):
        case=ROOT/"examples/csvjson"
        self.data={"schema":1,"contract":json.loads((case/"contract.json").read_text()),
                   "files":{"csvjson.py":{"mode":420,"base64":base64.b64encode((case/"project/csvjson.py").read_bytes()).decode()}}}
    def test_no_os_io_and_exact_roundtrip(self):
        with patch("os.open",side_effect=AssertionError("portable mode attempted a file open")):
            f=portable.request("frame",encoded(self.data))
        self.assertEqual(f["source_origin"],"caller_supplied_bytes")
        self.assertFalse(f["host_tree_attested"])
        action={"action":"propose","edits":[{"span":"v0:s1","replacement":"# 한글\r\n"}]}
        r=portable.request("propose",encoded({**self.data,"action":action,"base_digest":f["base"],"contract_digest":f["contract"]}))
        self.assertEqual(r["status"],"unverified")
        self.assertIn("\r\n",r["diagnostic_patch"])
        inspected=portable.request("inspect",encoded({**self.data,"patch":r["diagnostic_patch"]}))
        self.assertEqual(inspected["candidate"],r["candidate"])
        self.assertEqual(inspected["observed_checks"],0)

        # Optional legacy inspect pins are revision assertions, not fields to
        # ignore. Use an exact patch that remains valid after unrelated drift.
        from harness.contract import Contract, OpenItem
        contract=Contract.from_request("Set the selected neutral rate to 2.",
                                       read_paths=["prefs.txt","guide.txt"],edit_paths=["prefs.txt"])
        def entry(raw,mode):
            return {"base64":base64.b64encode(raw).decode(),"mode":mode}
        bundle={"schema":1,"contract":json.loads(contract.canonical_json()),
                "files":{"prefs.txt":entry(b"rate = 1\n",0o640),"guide.txt":entry(b"owner note\n",0o444)},
                "patch":"--- a/prefs.txt\n+++ b/prefs.txt\n@@ -1 +1 @@\n-rate = 1\n+rate = 2\n"}
        result=portable.request("inspect",encoded(bundle))
        self.assertEqual((result["status"],result["observed_checks"],result["changed_paths"],result["original_written"]),
                         ("unverified",0,["prefs.txt"],False))
        pins={"base_digest":result["base"],"contract_digest":result["contract"]}
        for selected in ({"base_digest":pins["base_digest"]},{"contract_digest":pins["contract_digest"]},pins):
            self.assertEqual(encoded(portable.request("inspect",encoded({**bundle,**selected}))),encoded(result))
        # A stale/malformed supplied pin must be rejected before the replay
        # function is reached, even with the other correct pin or none at all.
        def reject_pin(data,field):
            with patch("harness.portable.workspace.apply_patch",side_effect=AssertionError("stale inspect replay")) as replay:
                with self.assertRaisesRegex(ValueError,field):
                    portable.request("inspect",encoded(data))
                replay.assert_not_called()
        for field in pins:
            for bad in (None,True,42,[],{},"","0"*64,"G"*64):
                for other_present in (False,True):
                    with self.subTest(field=field,bad=bad,other_present=other_present):
                        supplied=pins if other_present else {}
                        reject_pin({**bundle,**supplied,field:bad},field)
        drifted={**bundle,"files":{**bundle["files"],"guide.txt":entry(b"new owner note\n",0o444)}}
        fresh=portable.request("inspect",encoded(drifted))
        self.assertNotEqual(fresh["base"],result["base"])
        self.assertEqual(fresh["contract"],result["contract"])
        self.assertEqual(portable.request("inspect",encoded({**drifted,"contract_digest":pins["contract_digest"]})),fresh)
        with self.subTest(revision="base"):
            reject_pin({**drifted,**pins},"base_digest")
        # A pending decision can still be inspected, with its own exact pin.
        pending=contract.revise(open_items=(OpenItem("decision","What is the desired format?",("request",)),))
        revised={**bundle,"contract":json.loads(pending.canonical_json())}
        fresh=portable.request("inspect",encoded(revised))
        self.assertEqual(fresh["base"],result["base"])
        self.assertNotEqual(fresh["contract"],result["contract"])
        self.assertEqual(fresh["status"],"unverified")
        self.assertEqual(portable.request("inspect",encoded({**revised,"base_digest":pins["base_digest"]})),fresh)
        self.assertEqual(portable.request("inspect",encoded({**revised,"base_digest":pins["base_digest"],"contract_digest":fresh["contract"]})),fresh)
        with self.subTest(revision="contract"):
            reject_pin({**revised,**pins},"contract_digest")
        with self.assertRaises(ValueError):
            portable.request("inspect",encoded({**bundle,**pins,"patch":"--- a/guide.txt\n+++ b/guide.txt\n@@ -1 +1 @@\n-owner note\n+changed\n"}))
        # v1 frame still ignores optional pins; v1 propose still requires both.
        self.assertEqual(portable.request("frame",encoded({**self.data,"base_digest":None,"contract_digest":"stale"})),f)
        with self.assertRaises(ValueError):
            portable.request("propose",encoded({**self.data,"action":action,"base_digest":f["base"]}))
    def test_reject_path_outside_or_invalid_bytes(self):
        from copy import deepcopy
        for what in ("scope","encoding","mode"):
            d=deepcopy(self.data)
            if what=="scope": d["files"]["../extra"]={"mode":420,"base64":""}
            elif what=="encoding": d["files"]["csvjson.py"]["base64"]="***"
            else: d["files"]["csvjson.py"]["mode"]=True
            with self.subTest(what=what),self.assertRaises(ValueError):
                portable.request("frame",encoded(d))
    def test_duplicate_and_excessive_input(self):
        for buf in (b'{"schema":1,"schema":1}',b'['*2000+b']'*2000,b' '*((4<<20)+1)):
            with self.assertRaises(ValueError): portable.request("frame",buf)
    def test_real_entrypoint_ascii_wire(self):
        proc=subprocess.run([sys.executable,"-B","-m","harness","portable","frame"],
                            input=encoded(self.data),capture_output=True,cwd=ROOT,
                            env={**os.environ,"PYTHONPATH":"src"},check=True)
        self.assertEqual(json.loads(proc.stdout.decode("ascii"))["source_origin"],"caller_supplied_bytes")

        # Exercise the actual README's shipped V1 frame/propose/inspect cycle
        # across separate CLI calls; the CSV source remains inert data.
        from hashlib import sha256
        from harness import workspace
        from harness.contract import Contract
        case=ROOT/"examples/csvjson"
        bundle_path=case/"portable-frame.json"; action_path=case/"reference-action.json"
        source=case/"project/csvjson.py"; contract_path=case/"contract.json"
        golden=ROOT/"bench/smoke/patches/reference.diff"
        original={p:p.read_bytes() for p in (bundle_path,action_path,source,contract_path,golden)}
        bundle=json.loads(original[bundle_path]); action=json.loads(original[action_path])
        self.assertEqual(bundle["contract"],json.loads(original[contract_path]))
        item=bundle["files"]["csvjson.py"]; raw=base64.b64decode(item["base64"],validate=True)
        # The distributed bundle carries LF; the checkout alone may be CRLF.
        self.assertEqual(raw.decode("utf-8"),source.read_text(encoding="utf-8"))
        self.assertEqual(item["mode"],0o644)
        contract=Contract.from_dict(bundle["contract"])
        base=workspace.Snapshot({"csvjson.py":workspace.FileEntry(raw,item["mode"])},frozenset(contract.edit_paths))
        def call(kind,data,rc=0):
            proc=subprocess.run([sys.executable,"-B","-m","harness","portable",kind],
                                input=encoded(data),capture_output=True,cwd=ROOT,
                                env={**os.environ,"PYTHONPATH":"src"},timeout=8)
            self.assertEqual(proc.returncode,rc,proc.stdout+proc.stderr)
            self.assertEqual(proc.stderr,b"")
            return json.loads(proc.stdout.decode("ascii"))
        frame=call("frame",bundle)
        pinned={**bundle,"base_digest":frame["base"],"contract_digest":frame["contract"]}
        proposal=call("propose",{**pinned,"action":action})
        inspection=call("inspect",{**pinned,"patch":proposal["diagnostic_patch"]})
        self.assertEqual(len(action["edits"]),1)
        edit=action["edits"][0]; self.assertIn(edit["span"],frame["shown"])
        expected=workspace.Snapshot({"csvjson.py":workspace.FileEntry(edit["replacement"].encode("utf-8"),item["mode"])},base.editable)
        patch_text=proposal["diagnostic_patch"]
        self.assertEqual(patch_text,golden.read_text(encoding="utf-8"))
        self.assertEqual(workspace.apply_patch(base,patch_text),expected)
        self.assertEqual(proposal["candidate"],expected.digest)
        self.assertEqual(inspection["candidate"],expected.digest)
        self.assertEqual(inspection["changed_paths"],["csvjson.py"])
        self.assertEqual(proposal["diagnostic_patch_sha256"],sha256(patch_text.encode()).hexdigest())
        self.assertEqual(inspection["patch_sha256"],proposal["diagnostic_patch_sha256"])
        for report in (frame,proposal,inspection):
            self.assertEqual((report["status"],report["observed_checks"],report["original_written"]),("unverified",0,False))
            self.assertEqual((report["base"],report["contract"]),(base.digest,contract.digest))
            self.assertEqual(report["source_origin"],"caller_supplied_bytes")
            self.assertIs(report["host_tree_attested"],False)
            self.assertIs(report["project_execution"],False)
        self.assertEqual({p:p.read_bytes() for p in original},original)

        # The external V1 caller re-frames with cumulative extra read IDs.
        files={"a-index.txt":workspace.FileEntry(b"owner index\n",0o444),
               "b-settings.txt":workspace.FileEntry(b"rate = 1\r\n",0o640),
               "c-guide.txt":workspace.FileEntry(b"reference only\n",0o444)}
        c=Contract.from_request("Set the rate to 2; retain unrelated content.",
                                read_paths=sorted(files),edit_paths=["b-settings.txt"])
        b=workspace.Snapshot(files,frozenset(c.edit_paths))
        packet={"schema":1,"contract":json.loads(c.canonical_json()),"files":{
            p:{"base64":base64.b64encode(e.data).decode(),"mode":e.mode} for p,e in files.items()}}
        unchanged=encoded(packet)
        def spans(f): return json.loads(f["messages"][1]["content"].split("\n",1)[1])["spans"]
        first=call("frame",packet); catalog=spans(first)
        target,guide=(next(k for k,v in catalog.items() if v.startswith(p+" bytes "))
                      for p in ("b-settings.txt","c-guide.txt"))
        for k in (target,guide):
            self.assertNotIn(k,first["shown"])
            self.assertTrue(catalog[k].endswith("; read to see"))
        for kind in ("read","decline"):
            self.assertIn('"action":"'+kind+'"',first["messages"][0]["content"])
        reads=[]
        for k,text in ((target,"editable\nrate = 1\r\n"),(guide,"read-only\nreference only\n")):
            reads.append(k); latest=call("frame",{**packet,"read":reads})
            self.assertEqual(set(latest["shown"]),set(first["shown"])|set(reads))
            self.assertTrue(spans(latest)[k].endswith(text))
            self.assertEqual((latest["base"],latest["contract"]),(first["base"],first["contract"]))
        bound={**packet,"base_digest":latest["base"],"contract_digest":latest["contract"]}
        action={"action":"propose","edits":[{"span":target,"replacement":"rate = 2\r\n"}]}
        admitted=call("propose",{**bound,"read":reads,"action":action})
        expected=workspace.Snapshot({**files,"b-settings.txt":workspace.FileEntry(b"rate = 2\r\n",0o640)},b.editable)
        self.assertEqual(workspace.apply_patch(b,admitted["diagnostic_patch"]),expected)
        self.assertEqual((admitted["candidate"],admitted["status"],admitted["observed_checks"],admitted["original_written"]),
                         (expected.digest,"unverified",0,False))
        for extra,reply,reason in (({},action,"span_not_issued_or_not_editable"),
                ({"read":reads},{"action":"read","span":target},"expected a propose action"),
                ({"read":reads},{"action":"decline","reason":"Need more owner information."},"expected a propose action")):
            rejected=call("propose",{**bound,**extra,"action":reply},3)
            self.assertEqual((rejected["status"],rejected["reason"]),("unverified",reason))
            self.assertNotIn("diagnostic_patch",rejected)
        self.assertEqual(encoded(packet),unchanged)

class UnsupportedHostTests(unittest.TestCase):
    def test_live_mode_refuses_without_touching_input(self):
        from harness import cli, workspace
        import io
        from contextlib import redirect_stdout
        cap=workspace.CaptureCapability(False,"test: missing live capture")
        with patch.object(workspace,"capture_capability",return_value=cap), \
             patch.object(cli,"load_contract",side_effect=AssertionError("should not open manifest")), \
             patch.object(workspace,"capture",side_effect=AssertionError("should not open input")), \
             redirect_stdout(io.StringIO()) as output:
            rc=cli.main(["run","--repo","nonexistent","--contract","not-opened"])
        self.assertEqual(rc,3)
        self.assertEqual(json.loads(output.getvalue())["status"],"unverified")

    def _assert_native_identity_unavailable(self, calculate):
        import builtins
        from harness import acceptance, python_wasi as host
        real_import = builtins.__import__

        def reject_worker(name, globals=None, locals=None, fromlist=(), level=0):
            if (name == "resource" or name.endswith("_python_wasi_worker")
                    or "_python_wasi_worker" in (fromlist or ())):
                raise AssertionError("unsupported host attempted native worker import")
            return real_import(name, globals, locals, fromlist, level)

        for system in ("darwin", "win32"):
            with self.subTest(system=system), patch.object(sys, "platform", system), \
                    patch.object(builtins, "__import__", side_effect=reject_worker), \
                    patch.object(host.subprocess, "Popen", side_effect=AssertionError("unexpected startup")), \
                    patch.object(host.PythonWasiRunner, "__enter__", side_effect=AssertionError("unexpected runner")):
                with self.assertRaisesRegex(acceptance.AdmissionError, "requires Linux.*held"):
                    calculate()

    def test_direct_identity_refuses_unsupported_platform_before_worker_import(self):
        from harness import acceptance
        self._assert_native_identity_unavailable(acceptance.expected_environment)

    def test_package_identity_refuses_unsupported_platform_before_worker_import(self):
        from harness import package_acceptance
        from harness.contract import Contract
        public = Contract.from_dict(json.loads((ROOT / "examples/package_labels/contract.json").read_bytes()))
        self._assert_native_identity_unavailable(
            lambda: package_acceptance.expected_environments(public, public))
