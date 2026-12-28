"""Mixed evidence checks on a fresh fictional geology collection.

Markup checks use real contract validation and compiler output. Browser
classifier inputs are explicitly synthetic observation records; no browser
launch, rendering or source-byte/delivery claim.
"""
from copy import deepcopy
from html import escape
import unittest

from dmh.browser import _assess_profile, _expected_images, browser_check
from dmh.checks import static_check
from dmh.compiler import compile_page
from dmh.contract import validate_brief, validate_recipe


def inputs():
    assets = [
        {"id":name+"-image","path":"assets/"+name+".webp","alt":"Original "+name+" study",
         "license":"owner original","width":960,"height":640,"focal_x":.5,"focal_y":.5}
        for name in ("cover","basalt","quartz","clay")
    ]
    evidence = [
        {"id":"first","title":"Basalt texture","body":"A fictional dark stone sample.",
         "label":"01 — Texture","asset_id":"basalt-image"},
        {"id":"middle","title":"Quartz notes","body":"A textual record of a pale sample.",
         "label":"02 — Note","asset_id":"quartz-image"},
        {"id":"third","title":"Clay surface","body":"A fictional warm earth sample.",
         "label":"03 — Surface","asset_id":"clay-image"},
        {"id":"last","title":"Archive note","body":"A final text-only record.",
         "label":"04 — Index","asset_id":None},
    ]
    brief = {
        "schema":"dmh.brief.v1","id":"geology-samples","locale":"en",
        "goal":"Present independent fictional geology studies.",
        "subject":"Local geology collection","audience":"Curious visitors",
        "copy":{"headline":"Stones and surfaces","lead":"An independent collection of studies.",
                "adjacent_heading":"Four samples","adjacent_lead":"Review each material record."},
        "actions":[{"id":"view","label":"View samples","href":"#dmh-adjacent"}],
        "assets":assets,"evidence":evidence,
        "constraints":{"allow_media":True,"tone":"quiet editorial","preserve_marker_scope":True},
    }
    recipe = {
        "schema":"dmh.recipe.v1","brief_id":brief["id"],
        "hero":{"layout":"split","variant":"image","media_id":"cover-image",
                "action_ids":["view"],"knobs":{}},
        "adjacent":{"layout":"evidence_grid","variant":"mixed","evidence_ids":[e["id"] for e in evidence],
                    "image_evidence_ids":["first","third"],"knobs":{"columns":2,"feature_weight":1,"gap_px":20}},
        "theme":{"palette":{"canvas":"#FAFAFA","surface":"#EEEEEE","ink":"#111111",
                            "muted":"#444444","accent":"#1D4F47","accent_ink":"#FFFFFF","border":"#B0B0B0"},
                 "font_pair":"system_sans","density":"regular"},"treatments":[],
    }
    b=validate_brief(brief)
    return b,validate_recipe(recipe,b)


def image(asset):
    return '<img src="'+escape(asset["path"],quote=True)+'" alt="'+escape(asset["alt"],quote=True)+'">'


def page(b, media=None, *, outside="", style=""):
    assets={a["id"]:a for a in b["assets"]}
    c=b["copy"]
    mapping={"first":["basalt-image"],"third":["clay-image"]} if media is None else media
    records=[]
    for e in b["evidence"]:
        pictures="".join(image(assets[k]) for k in mapping.get(e["id"],[]))
        records.append('<article><h3>'+escape(e["title"])+'</h3><p>'+escape(e["label"])+'</p><p>'
                       +escape(e["body"])+'</p>'+pictures+'</article>')
    # Ordinary semantic markup need not contain compiler role markers.
    return ('<!doctype html><html lang="en"><head><title>Collection</title>'+style+'</head><body>'
            '<section id="dmh-hero"><h1>'+escape(c["headline"])+'</h1><p>'+escape(c["lead"])
            +'</p><a href="#dmh-adjacent">View samples</a>'+image(assets["cover-image"])+'</section>'
            '<section id="dmh-adjacent"><h2>'+escape(c["adjacent_heading"])+'</h2><p>'
            +escape(c["adjacent_lead"])+'</p>'+"".join(records)+'</section>'+outside+'</body></html>')


def codes(result):
    return {e["code"] for e in result["hard_errors"]}


class MixedStaticChecks(unittest.TestCase):
    def setUp(self):
        self.brief,self.recipe=inputs()
        self.asset={a["id"]:a for a in self.brief["assets"]}

    def test_exact_mixed_semantic_page_and_unchanged_inputs(self):
        before=(deepcopy(self.brief),deepcopy(self.recipe))
        r=static_check(self.brief,self.recipe,page(self.brief))
        self.assertEqual(r["static_status"],"pass",r)
        self.assertEqual(r["rendered"],"UNOBSERVED")
        self.assertEqual(r["asset_files"],"UNOBSERVED")
        self.assertEqual(r["scope_original"],"UNOBSERVED")
        self.assertEqual((self.brief,self.recipe),before)

    def test_real_compiler_output_checks_subset(self):
        html=compile_page(self.brief,self.recipe)
        r=static_check(self.brief,self.recipe,html)
        self.assertEqual(r["static_status"],"pass",r)
        self.assertIn('src="assets/basalt.webp"',html)
        self.assertIn('src="assets/clay.webp"',html)
        self.assertNotIn('src="assets/quartz.webp"',html)
        self.assertEqual(r["rendered"],"UNOBSERVED")

    def test_missing_unselected_extra_and_ordered_media(self):
        cases=(
            ({"third":["clay-image"]},"adjacent_media"),
            ({"first":["basalt-image"],"middle":["quartz-image"],"third":["clay-image"]},"asset_reference"),
            ({"first":["clay-image"],"third":["basalt-image"]},"adjacent_media"),
            ({"first":["basalt-image","basalt-image"],"third":["clay-image"]},"adjacent_media"),
        )
        for media,code in cases:
            with self.subTest(media=media):
                self.assertIn(code,codes(static_check(self.brief,self.recipe,page(self.brief,media))))

    def test_same_asset_roster_in_wrong_text_entry_fails(self):
        media={"middle":["basalt-image"],"third":["clay-image"]}
        r=static_check(self.brief,self.recipe,page(self.brief,media))
        self.assertEqual(r["static_status"],"fail")
        self.assertNotIn("adjacent_media",codes(r))  # asset list/order alone matches
        self.assertIn("evidence_record",codes(r))

    def test_no_duplicate_selected_image_elsewhere_or_background_reuse(self):
        extra=image(self.asset["basalt-image"])
        self.assertIn("mixed_media_scope",codes(static_check(
            self.brief,self.recipe,page(self.brief,outside=extra))))
        css='<style>#dmh-adjacent article {background-image:url("assets/basalt.webp");}</style>'
        self.assertIn("mixed_media_scope",codes(static_check(
            self.brief,self.recipe,page(self.brief,style=css))))
        # Hidden duplicate inside selected row also fails the all-image roster.
        html=page(self.brief).replace("</article>",'<span hidden>'+extra+'</span></article>',1)
        self.assertIn("adjacent_media",codes(static_check(self.brief,self.recipe,html)))

    def test_invalid_mixed_subset_refused_before_html_acceptance(self):
        for ids in ([],["third","first"],["first","first"],["first","last"],
                    ["first","middle","third","last"]):
            with self.subTest(ids=ids):
                r=deepcopy(self.recipe);r["adjacent"]["image_evidence_ids"]=ids
                self.assertIn("contract_invalid",codes(static_check(self.brief,r,page(self.brief))))


def role(key,asset=None):
    rect={"x":20,"y":40,"w":200,"h":28}
    return {"key":key,"visible":True,"shapes":[rect],"line_boxes":[rect] if asset is None else [],
            "clipped":False,"horizontal_outside":False,"asset_id":asset,
            "loaded":True if asset else None,"natural_width":960 if asset else None,
            "natural_height":640 if asset else None,
            "contrast":None if asset else {"ratio":5.5,"threshold":4.5}}


def simulated_profile(b,r):
    roles=[role(k) for k in ("headline:","lead:","action:view")]
    roles.append(role("image:cover-image","cover-image"))
    roles.extend(role(k) for k in ("adjacent-heading:","adjacent-lead:"))
    for e in b["evidence"]:
        for part in ("title","body","label"):
            roles.append(role("evidence-"+part+":"+e["id"]))
        if e["id"] in r["adjacent"]["image_evidence_ids"]:
            roles.append(role("image:"+e["id"],e["asset_id"]))
    o={"root_present":True,"root_count":1,"h1_count":1,"h2_count":1,
       "adjacent_heading_count":1,"action_ids":["view"],"evidence_ids":r["adjacent"]["evidence_ids"],
       "inner_width":390,"inner_height":844,"client_width":375,"scroll_width":375,
       "reduced_motion":True,"font_status":"loaded","roles":roles,"overlap":[]}
    return {"profile":"simulated-mixed","viewport_requested":{"width":390,"height":844},
            "motion_requested":"reduce","initial":deepcopy(o),"adjacent":deepcopy(o),
            "actions":[{"id":"view","count":1,"href":"#dmh-adjacent","hit":{"reachable":True},
                        "observed":True,"target":{"hash":"#dmh-adjacent","visible":True,"unoccluded":True}}],
            "focus":[{"id":"view","focus_visible":True,"indicator_style":True,"unoccluded":True}]}


class MixedBrowserClosureTests(unittest.TestCase):
    def setUp(self):
        self.brief,self.recipe=inputs()
        self.view=simulated_profile(self.brief,self.recipe)

    def codes(self):
        err,_,unk=_assess_profile(self.view,self.brief,self.recipe)
        return {x["code"] for x in err},{x["code"] for x in unk}

    def test_exact_selected_asset_closure_and_simulated_role_order(self):
        self.assertEqual(_expected_images(self.brief,self.recipe),
                         ["cover-image","basalt-image","clay-image"])
        self.assertEqual(self.codes(),(set(),set()))
        result=browser_check("does-not-exist",backend="none",brief=self.brief,recipe=self.recipe)
        self.assertEqual(result["rendered"],"UNOBSERVED")
        self.assertFalse(result["verified_delivery"])

    def test_same_asset_roster_attached_to_wrong_semantic_role(self):
        for v in ("initial","adjacent"):
            for item in self.view[v]["roles"]:
                if item["key"]=="image:first":
                    item["key"]="image:middle"
        errors,_=self.codes()
        self.assertNotIn("rendered_image_roster_mismatch",errors)
        self.assertIn("rendered_image_role_mismatch",errors)

    def test_missing_selected_and_unselected_linked_media_refused(self):
        roles=self.view["initial"]["roles"]
        roles[:]=[x for x in roles if x["key"]!="image:third"]
        roles.append(role("image:middle","quartz-image"))
        errors,_=self.codes()
        self.assertTrue({"rendered_image_roster_mismatch","rendered_image_role_mismatch"}<=errors)

    def test_observed_img_without_asset_id_not_treated_as_text(self):
        self.view["initial"]["roles"].append(role("image:middle"))
        errors,_=self.codes()
        self.assertIn("rendered_image_role_mismatch",errors)


if __name__=="__main__":
    unittest.main()
