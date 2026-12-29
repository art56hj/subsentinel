"""CLI assist only: isolated Playwright browser, no stored login or automated cancellation."""
import argparse
from ingest import PLAYBOOKS
from schema import norm
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("vendor");args=parser.parse_args()
    play=PLAYBOOKS.get(norm(args.vendor))
    if not play:raise SystemExit("No curated playbook for this vendor.")
    print(play[1]);print("This opens a fresh browser. Login and cancel manually; no passwords are read and no actions are clicked.")
    if input("Type OPEN to approve opening the official account page: ").strip()!="OPEN":return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=False)
        context=browser.new_context();page=context.new_page();page.goto(play[0])
        input("Complete your own review in the browser. Press Enter here to close it.")
        context.close();browser.close()
if __name__=="__main__":main()
