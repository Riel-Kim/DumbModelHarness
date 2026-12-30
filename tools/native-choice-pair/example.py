"""Write an example document to standard output."""
from pathlib import Path

from choice_pair import ChoiceDocument


def main():
    facts = Path(__file__).with_name("example.json").read_bytes()
    fragment = ChoiceDocument(facts).choice_pair(
        "bench", "sorter", instance_label="Practice sorter"
    )
    print(
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Marble routing</title>\n<style>\n' + fragment.css +
        '</style></head><body><main><h1>Practice sorter</h1>\n' +
        fragment.html + '</main></body></html>'
    )


if __name__ == "__main__":
    main()
