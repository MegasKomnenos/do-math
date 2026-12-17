"""Write and check a mathematical paper from a research instance.

A new paper requires a formal proof that settles the original proposition
(the root) or its negation. The article presents the argument in English.
A separate file, correspondence.json, links each numbered statement to
its Lean declaration and written record.

Before the first paper, review ../reference/paper-method.md with the user
and obtain their confirmation. Check permission for unattended work and
account use separately. See ../operator/paper.md for the full procedure.

To preview a new paper, choose a new or empty output folder and run

    python paper.py INSTANCE --out FOLDER --dry-run

The preview starts no sessions and fetches nothing. Omit --dry-run to
begin production. The command can download missing model articles and
replace local copies that differ from the manifest.

By default the command writes paper.tex and references.bib. Successful
typesetting also produces paper.pdf. Keep the folder intact for further
work. Check that log.json ends with an "end" event whose
status differs from "failed". Look under "open" for outstanding findings,
"kept" for reasons the editors retained text and "not_done" for skips.
Earlier "not done" events can reveal skips that later checks superseded.

For each statement marked "not compared" in correspondence.json, look
for not_done in the comparison object. A missing verdict counts as an
open finding unless that object records a skipped check.

Exit codes
  0  Successful preview, finished draft or typeset paper with no open
     findings. Some checks may still have been skipped.
  1  The command failed or refused the request.
  2  Findings remain open, or the command printed usage for invalid options.
  3  The manuscript is ready with no open findings, but no TeX command
     was available.

For an interrupted standalone run with materials.json, check the last
event in log.json. If the event is missing, is not an "end" event or has
status "failed", fix the cause and use --resume. A pass that ended with
"open_findings" has finished. Follow the advice for those findings.
During packaging, let the package command handle all follow-up work.
"""
import argparse
from collections import Counter
from contextlib import contextmanager, nullcontext
import difflib
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from canon import BIB_ENTRY, WINDOWS_RESERVED, Canon, read_question_account, read_record, sha256_text
from canon_tool import lean_text
from cli_adapter import build_command, provider_for_model
from command_sessions import (PARALLEL, Sessions, Stop, Unusable, alone, collapsed, interrupt_on_termination, is_text,
                              read_file)
import depmap
from knowledge import ROOT_QUESTION, STANDINGS, replay, replay_stamp, root_settlement
from runtime_support import contain_session_processes, popen_options, read_json, require_current_instance, write_json, write_text

REFERENCE = Path(__file__).resolve().parents[1] / 'reference'
METHOD = REFERENCE / 'paper-method.md'
READER_SECTION = 'The reader'  # the part of the method that the reading session receives, and nothing else of it
# This heading separates the common production instructions from the independent
# comparison with published articles and the user's account of the checks.
LIKENESS_SECTION = 'Comparing the manuscript with published articles'
EXEMPLARS = Path(__file__).resolve().parents[1] / 'exemplars'  # the collection: manifest.json, <key>.tex, fetch.py
MANIFEST_FIELDS = ('key', 'arxiv', 'title', 'authors', 'journal', 'year', 'category', 'field', 'pages', 'licence',
                   'abstract', 'sha256', 'why')

PLAN_ATTEMPTS = 3      # planning sessions before the command gives up on a plan it can carry out
REPAIR_ROUNDS = 3      # repair sessions for one round of machine checks and typesetting
READING_ROUNDS = 3     # independent readings at one time; the repair after the last one is narrow (narrow_run)
CHOSEN_PAPERS = 6      # papers of the collection the plan chooses for the paper to be written like
SECTION_PAPERS = 2     # of those, the papers the plan names for one section; its writer reads them whole
LIKENESS_PAPERS = 4   # papers the plan did not choose, given to one reading beside real papers
LIKENESS_ROUNDS = 8    # readings beside real papers at the most
LIKENESS_CLEAN = 2     # readings in succession without a departure that end those readings
COMPARISON_ROUNDS = 2  # comparisons of the statements; a repair follows every one but the last
TEX_SECONDS = 600      # one TeX command
FETCH_SECONDS = 3600   # one run of the collection's fetch.py
WIDE_PT = 5.0          # a line this many points wider than the text block is sent back to be broken
WIDE = 'lines wider than the text block'
UNCOMPARED = 'numbered statements whose present text was not compared with their elements'
READING = 'reading of the manuscript by itself'
LIKENESS = 'reading of the manuscript beside real papers'
COMPARISON = 'comparison of the numbered statements with their elements'
COVERAGE = 'comparison of the running text with the elements'
MACHINE = 'machine checks of the manuscript'
TYPESETTING = 'typesetting'
RETRY_WRITING = '--resume retries with the saved plan and materials.'
RETRY_TYPESETTING = '--typeset-only repeats the checks and typesetting with the saved plan and materials.'
# The checks whose findings a repair session can take up one by one, each with the kind of repair that does. The last
# repair that a reading receives, the repair of what the comparison of the running text found, and every repair of
# findings that a finished run left open, is a narrow one: it changes the passages its findings name, and a session
# then reads the passages it changed (Paper.narrow_run).
NARROW_KINDS = {READING: 'reading', LIKENESS: 'likeness', COMPARISON: 'comparison', COVERAGE: 'coverage'}
# The checks whose findings the stage `resolve` closes: each is answered by a change or by a reason, and one that is
# answered by a reason is listed under "kept" at the end of the run and is not open.
READINGS = (READING, LIKENESS)
# The reason with which such a finding is listed under "kept" when the session of the stage `resolve` answered it by
# a change, and the manuscript with the changes of that session failed and was put back (Paper.resolve, step `undo`).
RESOLVE_UNDONE = ('The editor changed the manuscript for this finding. Even after repairs the revised manuscript '
                  'failed the machine checks or typesetting. The command restored the previous plan and parts, '
                  'so this correction did not survive.')
# Why a plan with another title is sent back in a run that keeps the title of its paper (produce, `keep_title`).
TITLE_KEPT = ('Keep "title" exactly as it appears in plan.json. The frozen project metadata already carries '
              'this title.')
# The open list gives the reason for each unresolved finding under "open_because".
KEPT = 'The editor kept the text. '
# What follows a problem of the machine checks, the typesetting or the line widths that every repair session left
# as it was, before the reason its session gave (Paper.settle).
KEPT_PARTS = 'the editor left the parts unchanged: '
UNDONE = 'The command reversed this edit because a reader found it or a linked change unsound. '
UNANSWERED = 'The reader found that the changes did not resolve this finding. Check which edits survived. '
FAILING = ('The revised manuscript failed the machine checks or typesetting. The command reversed all changes '
           'from this repair. ')
NO_CHANGE = 'The editor reported a change, but the manuscript still matches the version the reader saw.'
ONCE_CONFIRMED = ('Only one completed reading since this report found no departures. The series ended before '
                  'a second reading could confirm the result.')
NOT_CONFIRMED = ('The series ended without a completed reading after this report. The later rounds were skipped.')
DIFFERS_NOW = 'The comparison after the repair of open findings still found a difference.'
DIFFERS_LATE = ('The statement needed another comparison after the ordinary comparison rounds. That check '
                'found a difference. No further repair follows this comparison in the current pass.')
COVERED_AGAIN = ('The new comparison of the running text reported this finding after the repair. '
                 'No further repair follows in this pass.')
CLOSING_ATTEMPTS = 3   # sessions that restate statements or take passages out, before the run gives up (Paper.close)
# The stages after the writing whose completion state.json records, in their order; each is a method of Paper.
STAGES = (('reading', 'read_and_repair'), ('likeness', 'read_beside_papers'), ('rereading', 'read_again'),
          ('comparison', 'compare'), ('resolve', 'resolve'), ('coverage', 'cover'), ('placement', 'place'))

ENGINES = ('tectonic', 'latexmk', 'pdflatex')
NUMBERED = ('theorem', 'proposition', 'lemma', 'corollary', 'definition')
ENVIRONMENT = re.compile(r'\\begin\{(' + '|'.join(NUMBERED) + r')\}(.*?)\\end\{\1\}', re.S)
PROOF_ENVIRONMENT = re.compile(r'\\begin\{proof\}.*?\\end\{proof\}', re.S)
# A displayed formula that can carry a label: the environments of amsmath that number their lines.
DISPLAY = re.compile(r'\\begin\{(equation|align|multline|gather|alignat|flalign|eqnarray)\}.*?\\end\{\1\}', re.S)
# The words by which a text names the proof assistant and its library, as whole words with these capitals; a
# letter on either side makes another word ("Leaning"), and a digit does not ("Lean4").
LEAN_WORDS = re.compile(r'(?<![A-Za-z])(?:Lean|Mathlib)(?![A-Za-z])')
FORBIDDEN = re.compile(r'\\(documentclass|usepackage|newcommand|renewcommand|providecommand|def|newtheorem|section|'
                       r'bibliography|bibliographystyle|maketitle|title|author|input|include|setcounter|numberwithin|'
                       r'newenvironment|renewenvironment|DeclareMathOperator|let)\b')
CITE = re.compile(r'\\cite\s*(?:\[[^\]]*\]\s*)?\{([^}]*)\}')
REF = re.compile(r'\\(?:eq|page)?ref\s*\{([^}]*)\}')
LABEL = re.compile(r'\\label\{([^}]*)\}')
SECTION_ID = re.compile(r'[a-z][a-z0-9-]*')
from package import MSC as MSC_CODE  # a code of the MSC 2020, such as 05A15; the pipeline holds its selection to the same form
from package import said as shortened  # a text on one line, cut at a word where it is longer than the length given
from package import TEX_LETTERS, TEX_MARKS  # TeX's commands for letters and for accents, which package.plain reads back
from package import counted  # a count with its noun in the number the count asks for: 1 finding, 3 findings
LABEL_FORM = re.compile(r'[a-z]+:[a-z0-9-]+')
OVERFULL = re.compile(r'Overfull \\hbox \(([0-9.]+)pt too wide\) '
                      r'(?:detected at line (\d+)|in (?:paragraph|alignment) at lines (\d+)--(\d+))')
# What TeX and BibTeX write when a file of the TeX installation is missing: the class, a package or the bibliography
# style of the preamble that the script supplies. No part can be the cause, since the machine checks keep
# \documentclass, \usepackage, \input, \include and \bibliographystyle out of the parts (FORBIDDEN).
MISSING_FILE = re.compile(r"LaTeX Error: File `[^']*' not found|I couldn't open style file \S+")

PREAMBLE = r'''\documentclass{amsart}
\usepackage{amssymb,url}
\newtheorem{theorem}{Theorem}[section]
\newtheorem{proposition}[theorem]{Proposition}
\newtheorem{lemma}[theorem]{Lemma}
\newtheorem{corollary}[theorem]{Corollary}
\theoremstyle{definition}
\newtheorem{definition}[theorem]{Definition}
\theoremstyle{remark}
\newtheorem*{remark}{Remark}
\numberwithin{equation}{section}
\makeatletter
\def\subsection{\@startsection{subsection}{2}\z@{.5\linespacing\@plus.7\linespacing}{-.5em}{\normalfont\bfseries\boldmath}}
\makeatother
'''
# `url` is loaded for the list of references: an entry of the bibliography may give an address with \url, as an
# entry of a web page usually does, and neither amsart nor amssymb defines that command.
# The definition of \subsection is that of amsart with \boldmath added: the heading of a subsection is bold, and
# a formula in it is then bold as well, where the class alone leaves the formula in the weight of the text.
# amsart centres the running head in the line that carries the page number at its outer end, and does not shorten
# it. A head wider than this share of the line would be printed over the page number and out into the margin, so
# such a head is left out and the line carries the page number alone.
RUNNING_HEAD = (r'\sbox0{\normalfont\scriptsize\RunningHead}\ifdim\wd0>.85\textwidth\markboth{}{}'
                r'\else\markboth{\RunningHead}{\RunningHead}\fi')


def not_done_lines(entries):
    """The checks that a run records as not done (Sessions.session), one sentence for each, as a report gives them."""
    return [f"Check skipped after {entry['attempts']} attempts: {entry['what']}. "
            "A model safeguard stopped every attempt." for entry in entries]


def method_part(title, text=None):
    """One section of the method document, by its heading."""
    if text is None:
        text = read_file(METHOD)
    match = re.search(r'^## ' + re.escape(title) + r'\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    if not match:
        raise Stop(f'{METHOD} has no section "{title}"')
    return match[1].strip()


def method_before_checks():
    """Production guidance excludes user confirmation and the independent and post-writing checks."""
    text = read_file(METHOD)
    start = re.search(r'^## ' + re.escape(READER_SECTION) + r'\n', text, re.M)
    end = re.search(r'^## ' + re.escape(LIKENESS_SECTION) + r'\n', text, re.M)
    if not start or not end or start.start() >= end.start():
        raise Stop(f'{METHOD} must have "{READER_SECTION}" before "{LIKENESS_SECTION}"')
    return '# How the paper is written\n\n' + text[start.start():end.start()]


def method_sections(*titles):
    """These sections of the method document, for a session with a specific comparison or correction to make."""
    text = read_file(METHOD)
    sections = (f'## {title}\n\n{method_part(title, text)}' for title in titles)
    return '# How the paper is written\n\n' + '\n\n'.join(sections) + '\n'


# ----------------------------------------------------------------------------- the collection of real papers

KEY_FORM = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]*')


def collection_state():
    """Return the manifest, the text of each matching copy and the keys that need fetching."""
    path = EXEMPLARS / 'manifest.json'
    if not path.is_file():
        raise Stop(f'the collection of papers has no manifest: {path} is missing')
    try:
        manifest = json.loads(read_file(path))
    except ValueError as exc:
        raise Stop(f'{path} is not JSON: {exc}')
    if not isinstance(manifest, list) or not all(isinstance(entry, dict) for entry in manifest):
        raise Stop(f'{path} must contain an array of objects, one per paper')
    for number, entry in enumerate(manifest, 1):
        lacking = [field for field in MANIFEST_FIELDS if field not in entry]
        if lacking:
            raise Stop(f'{path}: paper {number} lacks ' + ', '.join(lacking))
        if not (isinstance(entry['key'], str) and KEY_FORM.fullmatch(entry['key'])):
            raise Stop(f"{path}: paper {number} has the key {entry['key']!r}, which cannot name a file")
    keys = [entry['key'] for entry in manifest]
    if len(set(keys)) != len(keys):
        raise Stop(f'{path}: two papers have the same key')
    if len(keys) < CHOSEN_PAPERS + LIKENESS_PAPERS:
        raise Stop(f"{path} lists {counted(len(keys), 'paper')}. The collection needs at least "
                   f"{CHOSEN_PAPERS + LIKENESS_PAPERS} articles. The planner chooses {CHOSEN_PAPERS} as models "
                   f"and each comparison uses {LIKENESS_PAPERS} others.")
    papers, wrong = {}, []
    for entry in manifest:
        key = entry['key']
        path = EXEMPLARS / (key + '.tex')
        try:
            data = path.read_bytes() if path.is_file() else None
        except FileNotFoundError:
            data = None
        if data is None or hashlib.sha256(data).hexdigest() != entry['sha256']:
            wrong.append(key)
            papers[key] = ''
        else:
            papers[key] = data.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    return manifest, papers, wrong


def load_collection():
    """The manifest, the papers by key, and whether fetch.py had to be run; stops when papers stay wrong.

    A paper that is missing or differs from the manifest is fetched by the collection's own script,
    which is run once for all of them with the interpreter that runs this command."""
    manifest, papers, wrong = collection_state()
    fetched = None
    if wrong:
        fetch = EXEMPLARS / 'fetch.py'
        if not fetch.is_file():
            raise Stop(f'These articles are missing or differ from {EXEMPLARS / "manifest.json"}: '
                       + ', '.join(wrong) + f'. The script needed to rebuild them is missing: {fetch}')
        try:
            # -X utf8: fetch.py then prints in UTF-8 whatever the locale, and its output is read as UTF-8 below.
            done = subprocess.run([sys.executable, '-X', 'utf8', str(fetch)], cwd=EXEMPLARS, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=FETCH_SECONDS,
                                  **popen_options())
            output = done.stdout.decode('utf-8', errors='replace').replace('\r\n', '\n')
            fetched = {'missing_or_different': wrong, 'exit_code': done.returncode, 'output': output}
        except subprocess.TimeoutExpired:
            fetched = {'missing_or_different': wrong, 'exit_code': None,
                       'output': f'fetch.py did not finish within {FETCH_SECONDS} seconds'}
        except OSError as exc:
            raise Stop(f'{fetch} could not be started: {exc}')
        manifest, papers, wrong = collection_state()
        if wrong:
            # Everything that fetch.py printed: it says of each paper why the paper stayed wrong, and this stop is
            # recorded in no log, so the message is the one place that has it.
            printed = fetched['output'].strip()
            raise Stop(f'These articles are still missing or differ from {EXEMPLARS / "manifest.json"} '
                       + f'after fetch.py ran (exit code {fetched["exit_code"]}): ' + ', '.join(wrong)
                       + f'. Retry these articles with "{sys.executable}" "{fetch}" ' + ' '.join('--only ' + k for k in wrong)
                       + ('\nDetails from the fetch attempt:\n' + printed if printed else ''))
    return manifest, papers, fetched


def unfetched_collection():
    """The manifest, the papers by key and the keys that are missing or differ, for a dry run: nothing is fetched.

    A run fetches such a paper over the network; here it is an empty text."""
    return collection_state()


def render_exemplars(manifest):
    """exemplars.md: the list of the collection for the sessions."""
    lines = ['# The collection of papers', '',
             f'This collection contains {len(manifest)} articles from refereed journals. Each `exemplars/<key>.tex` is a reading '
             'copy rebuilt from the authors’ arXiv source. Page counts refer to that version. Choose models by '
             'subject and length, then read the articles themselves to see how they present the mathematics.', '']
    for entry in manifest:
        authors = entry['authors'] if isinstance(entry['authors'], list) else [entry['authors']]
        lines += [f"## `{entry['key']}`: {entry['title']}", '',
                  f"{', '.join(map(str, authors))}. {entry['journal']}, {entry['year']}.", '',
                  f"Field: {entry['field']}. Pages: {entry['pages']}.", '',
                  f"Abstract: {collapsed(str(entry['abstract']))}", '',
                  f"What to look for: {entry['why']}", '']
    return '\n'.join(lines)


def likeness_papers(manifest, chosen):
    """The papers the plan did not choose, in the order the readings beside real papers take them.

    Those whose field is the field of a chosen paper come first; each group keeps the order of the manifest."""
    fields = {entry['field'] for entry in manifest if entry['key'] in chosen}
    rest = [entry for entry in manifest if entry['key'] not in chosen]
    return [e['key'] for e in rest if e['field'] in fields] + [e['key'] for e in rest if e['field'] not in fields]


def check_likeness(report):
    """The reasons the script cannot pass on a report of a reading beside real papers: its shape only.

    Whether a departure is real is for the readings to judge; no quotation is looked up."""
    problems = []
    bad = problems.append
    if not is_text(report.get('likeness')):
        bad('output/likeness.json: "likeness" must be a nonempty string')
    departures = report.get('departures')
    if not isinstance(departures, list):
        return problems + ['output/likeness.json: "departures" must be an array. Use [] if there are no departures.']
    for number, departure in enumerate(departures, 1):
        where = f'departure {number}'
        if not isinstance(departure, dict):
            bad(f'{where} is not an object with "where", "quote", "evidence" and "difference"')
            continue
        for field in ('where', 'difference'):
            if not is_text(departure.get(field)):
                bad(f'{where}: "{field}" must be a nonempty string')
        if not isinstance(departure.get('quote'), str):
            bad(f'{where}: "quote" must be a string. Quote paper.tex exactly or use "" for an omission.')
        evidence = departure.get('evidence')
        if not isinstance(evidence, list) or not all(
                isinstance(item, dict) and isinstance(item.get('exemplar'), str) and isinstance(item.get('quote'), str)
                for item in evidence):
            bad(f'{where}: "evidence" must be an array of objects with string fields "exemplar" and "quote".')
    return problems


# ----------------------------------------------------------------------------- materials

def settling_proof(model):
    """The declaration whose formal proof settles the root: a proof of the root, or of its negation.

    Which proofs settle the root is knowledge.root_settlement's to say. Of several, the root's own proof is
    taken where it is one of them, and otherwise the first by name."""
    settlement = root_settlement(model)
    if settlement is None:
        raise Stop(f"the root is {model['root_state']}. A paper requires a formal proof of the root or its "
                   'negation (formal_proved or formal_refuted).')
    original = model['root_declaration']
    return original if original in settlement['proofs'] else settlement['proofs'][0]


def closing(draft, model):
    """The declarations that closed a gap of a draft and that the instance has, in the order of the gaps."""
    return list(dict.fromkeys(gap.get('closed_by') for gap in draft['gaps'] if gap.get('closed_by') in model['elements']))


def chosen_main(model, main):
    """The element that a run is told to take for the main result of the paper, when that changes anything.

    None when no element is named, or the one named is the declaration that settles the root, which
    is the main result of a paper anyway. Otherwise the element has to be a theorem of the instance
    whose proof is settled and formal; the command stops when it
    is not."""
    if main is None or main == settling_proof(model):
        return None
    element = model['elements'].get(main)
    if element is None:
        reason = 'the instance has no declaration of that name'
    elif element['kind'] != 'theorem':
        reason = 'it is a definition'
    elif element['settled'] and element['formal']:
        return main
    elif element['formal']:
        reason = 'its proof is formal but is not marked settled'
    elif element['settled']:
        reason = 'its proof is marked settled but is not formal'
    else:
        reason = 'its proof is neither settled nor formal'
    raise Stop(f'--main {main}: cannot use this declaration because {reason}. '
               'Choose a theorem of this instance whose own proof is marked both settled and formal.')


def settling(materials):
    """The declaration whose formal proof settles the root, as the materials name it.

    It is the main result of the paper unless another theorem was chosen for that (extract, `main`)."""
    return materials.get('settles', materials['main'])


def settled_words(materials):
    """Describe the settling declaration and the check against the question in words."""
    if materials['root']['state'] == 'formal_proved':
        return 'the root', 'matches the original proposition in words'
    return 'the negation of the root', 'negates the entire proposition given in words'


def reached(elements, name, first=('uses', 'mentions'), through=lambda n: True):
    """What an element of the materials rests on, through what the proofs name and the statements mention.

    The edges `first` of the element are followed, and then every edge of the elements that `through`
    lets pass. The element itself is not among what is returned."""
    found, pending = set(), [u for key in first for u in elements[name][key]]
    while pending:
        used = pending.pop()
        if used in found or used == name:
            continue
        found.add(used)
        if through(used):
            pending += elements[used]['uses'] + elements[used]['mentions']
    return found


def paper_model(instance):
    """Start a read outside the interval between publishing an event and installing its files."""
    stamp = replay_stamp(instance)
    state = Path(instance) / 'runner' / 'state.json'
    publication = read_json(state).get('publication') if state.is_file() else None
    if publication and not publication.get('installed') and publication['event']['id'] + '.json' in stamp[1]:
        raise Stop('The runner is installing a publication. Retry when it has finished.')
    return replay(instance), stamp


def paper_materials(instance, model, stamp, further, main):
    """Keep the records and definitions on the revision that supplied the proof verdicts."""
    try:
        materials = extract(instance, model, further, main)
    except KeyError:
        if replay_stamp(instance) == stamp:
            raise
    else:
        if replay_stamp(instance) == stamp:
            return materials
    raise Stop('The research changed while the command was reading the paper materials. Retry the command.')



def extract(instance, model, further=(), main=None):
    """The declarations and records reached for the paper through the dependencies described below.

    The elements are those reached from the settling proof through what each proof names and each
    statement mentions. A statement with several proofs is followed through the declaration that
    the proof above it names, so the other proofs and what only they rest on stay out. The proof of
    a result from the literature, a statement whose record names its source, is not followed either:
    the paper cites such a result and does not prove it (reference/paper-method.md), so what only
    that proof names stays out, and the element names nothing under "uses". The order is one of
    dependence: an element comes after everything it names or mentions.

    A declaration that is reached in this way is an element whatever its own proof stands as. Where
    that proof is not settled, the element carries "review_reason", review's reason where it did not
    confirm the proof or held it back, and "settled_through", the settled proofs of its statement. Its
    file gives both after the line on how the proof stands (element_lines), since the method has a
    writer treat a proof that review did not accept otherwise than the other proofs of the records.
    An element whose own proof is settled has neither key.

    `main` names the theorem that the paper is built around when that is not the declaration that
    settles the root (chosen_main): a stronger theorem, as a rule, from which the root follows. The
    materials are then what that theorem rests on together with the settling declaration and what
    it rests on. "main" is the chosen theorem, "settles" names the settling declaration, and the
    element of that declaration carries "settles". The theorem is reached first and the settling
    declaration after it, since as a rule the second rests on the first. Without `main`, or when it
    is the settling declaration, the materials are exactly what they are without this parameter.

    `further` names declarations that closed gaps in a draft. We visit eligible declarations first,
    following the same dependencies as for the main and settling results. A theorem qualifies here
    only if its own proof is settled and formal. The materials list qualifying names under "further"
    when there are any. Only elements reached exclusively through those names carry "outside".
    The Lean proof of a theorem credited to a source can still use such an element."""
    instance = Path(instance)
    canon = Canon(instance)
    index = canon.load_index()['entries']
    elements = model['elements']
    settles = settling_proof(model)
    main = chosen_main(model, main) or settles
    further = [name for name in dict.fromkeys(further) if name in elements and name not in (main, settles)
               and (elements[name]['kind'] != 'theorem' or (elements[name]['settled'] and elements[name]['formal']))]

    def proof_names(name):
        # A result from the literature is cited and its proof is not in the paper, so that proof is not followed.
        element = elements[name]
        return [] if element['kind'] == 'theorem' and element['source'] else element['uses']

    def below(name):
        return sorted({u for u in proof_names(name) + elements[name]['statement_uses'] if u in elements})

    order, seen = [], set()
    for start in (*further, main, settles):
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(below(start)))]
        while stack:
            name, rest = stack[-1]
            for used in rest:
                if used not in seen:
                    seen.add(used)
                    stack.append((used, iter(below(used))))
                    break
            else:
                order.append(name)
                stack.pop()
    rested = seen
    if further:
        # Only draft requests can add elements beyond the main and settling results.
        # Follow the same edges so that cited proofs remain excluded.
        rested = {main, settles}
        pending = list(rested)
        while pending:
            for used in below(pending.pop()):
                if used not in rested:
                    rested.add(used)
                    pending.append(used)
    # The elements that name or mention each one, in their order, by what the materials follow.
    users = {}
    for user in order:
        for used in below(user):
            users.setdefault(used, []).append(user)

    def sections_of(name):
        record = read_record(canon, name)
        return record['sections'] if record else {}

    def entry(name):
        element, sections = elements[name], sections_of(name)
        statement = element['kind'] == 'theorem'
        states = element['statement_of'] if statement and element['statement_of'] != name else None
        words, source = sections.get('Statement'), name
        if not words and states:
            words, source = sections_of(states).get('Statement'), states
        item = {'name': name, 'kind': 'statement' if statement else 'definition', 'weight': element['weight'],
                'short': element['short'], 'main': name == main, 'lean': element['statement'], 'states': states,
                'uses': [u for u in proof_names(name) if u in elements],
                'mentions': [u for u in element['statement_uses'] if u in elements],
                'used_by': users.get(name, []),
                'source': element['source'], 'description': sections.get('Description', element['description']),
                'statement': words or None, 'statement_from': source if words else None,
                'explanation': sections.get('Explanation'), 'proof': sections.get('Proof'),
                'literature': sections.get('Literature')}
        if statement:
            item.update(standing=element['standing'], settled=element['settled'], formal=element['formal'])
            if not element['settled']:
                # The record of this declaration holds a proof that review did not accept, or an accepted proof that
                # names a statement without a settled proof. Review gave a reason where it did not confirm the proof or
                # held it back, the two standings for which the frontier shows the reason as well (knowledge.frontier).
                judged = element['standing'] in ('not_confirmed', 'held')
                item.update(review_reason=(element['verdict'] or {}).get('reason') if judged else None,
                            settled_through=[proof for proof in elements[element['statement_of']]['proofs']
                                             if elements[proof]['settled']])
        else:
            # A run can begin while a runner still publishes, and the runner puts the modules of a publication
            # into the canon before its index (Runner.install_canon). Where the file of the definition's module
            # is ahead of the index read above, the place the index gives is a place in the earlier file. The
            # text is therefore taken only where it is the one the index was made from (canon_tool.lean_text);
            # otherwise the command stops, and it is given again.
            item['definition_text'] = lean_text(canon, index[name])
        if name not in rested:
            item['outside'] = True
        if name == settles != main:
            item['settles'] = True
        return item

    understanding, _ = read_question_account(canon, ROOT_QUESTION)
    bibliography = read_file(canon.bibliography) if canon.bibliography.is_file() else ''
    root = model['root_declaration']
    root_sections = sections_of(root)
    # Keep the original problem's attribution even when another declaration
    # represents the statement and the selected proof never mentions the original.
    literature = root_sections.get('Literature')
    if model['root'] != root:
        other = sections_of(model['root']).get('Literature')
        if other and other != literature:
            supplement = f"Literature in the record of the same statement under {model['root']}:\n\n{other}"
            literature = (literature + '\n\n' if literature else '') + supplement
    return {'revision': model['sequence'], 'root': {
                'name': root, 'state': model['root_state'], 'words': read_file(instance / 'root.md').strip(),
                'lean': elements[root]['statement'], 'statement': root_sections.get('Statement'),
                'explanation': root_sections.get('Explanation')},
            'main': main, 'axioms': elements[settles]['axioms'], 'allowed_axioms': model['allowed_axioms'],
            'understanding': understanding.strip(),
            # The Literature part of the root's record says where the problem comes from. Where another declaration
            # settles the root, the root is no element of the materials, and the head carries that part (head_lines).
            'root_literature': literature,
            'elements': [entry(name) for name in order],
            'bibliography': bibliography, 'bibliography_keys': BIB_ENTRY.findall(bibliography),
            'identifiers': sorted(set(elements) | {e['module'] for e in elements.values()}),
            **({'further': further} if further else {}), **({'settles': settles} if settles != main else {})}


def backquoted(values):
    return ', '.join('`' + value + '`' for value in values) or '(nothing)'


def main_lines(materials):
    """What the head of the materials says of a main result that is not the declaration that settles the root; no
    line when the settling declaration is the main result."""
    if 'settles' not in materials:
        return []
    main, settles = materials['main'], materials['settles']
    elements = {element['name']: element for element in materials['elements']}
    _, says = settled_words(materials)
    follows = (f'The recorded dependencies of `{settles}` include `{main}`. Check how the proof uses it.'
               if main in reached(elements, settles) else
               f'The materials show no dependence of `{settles}` on `{main}`. Establish any claimed connection explicitly.')
    return ['## The main result of the paper', '',
            f'The main result of this paper is `{main}`. ' + follows + ' State '
            f'`{main}` as the first theorem in the introduction. Give `{settles}` its own number, as a corollary '
            f'or a separate theorem. Check whether its statement {says}.', '']


def main_note(materials):
    """What a session that writes a plan is told beside the conditions under which the script accepts one, when
    the main result is not the declaration that settles the root; nothing otherwise."""
    if 'settles' not in materials:
        return ''
    main, settles = materials['main'], materials['settles']
    stated, says = settled_words(materials)
    return (f'\n\nState `{main}` as the first theorem in the introduction. Give `{settles}` its own number. '
            f'It states {stated}. Check whether `{settles}` {says}. This extra check applies only to `{settles}`. '
            'Check how the two results are connected in the records. Use a corollary if the settling statement '
            'follows from the main theorem in a few lines and a theorem otherwise.')


def head_lines(materials):
    """The root, how it was settled, and the account of the problem as a whole, as lines of a text."""
    root = materials['root']
    proved = root['state'] == 'formal_proved'
    lines = ['## The root', '', 'The original proposition in words', '',
             *('> ' + line for line in root['words'].splitlines()), '',
             'The original proposition in Lean', '', '```lean', 'theorem ' + root['lean'], '```', '',
             ('The research proved the root. ' if proved else 'The research refuted the root. ')
             + f"The declaration whose formal proof settles it is `{settling(materials)}`."
             + ('' if proved else ' It states the negation of the root.'),
             'Axioms used by the proof: ' + (', '.join(materials['axioms']) or 'none')
             + '. Axioms the instance allows: ' + ', '.join(materials['allowed_axioms']) + '.', '']
    if settling(materials) != root['name']:
        for title, text in (("The statement in the root's record", root['statement']),
                            ("The explanation in the root's record", root['explanation']),
                            ("The literature part of the root's record", materials['root_literature'])):
            if text:
                lines += [f'**{title}.**', '', text, '']
    elif materials['root_literature']:
        lines += ["**The literature part of the root's record.**", '', materials['root_literature'], '']
    lines += main_lines(materials)
    lines += ['## The account of the problem as a whole', '',
              materials['understanding'] or 'No account was supplied.', '']
    return lines


RECORD = (('Description', 'description'), ('Statement', 'statement'), ('Explanation', 'explanation'), ('Proof', 'proof'),
          ('Literature', 'literature'))
# Mark elements reached only through a draft request under the rules in extract.
OUTSIDE = ' · added for the draft of the paper'


def role_mark(element):
    """How a text marks the main result, and the declaration that settles the root when that is another element."""
    return (' · the main result' if element['main'] else '') + (' · settles the root' if element.get('settles') else '')


def order_note(materials):
    """What a text that lists the elements says of their number and their order, as one paragraph."""
    elements = materials['elements']
    note = (f'This list contains {counted(len(elements), "element")} in dependency order. Each element follows '
            'the declarations it uses within these materials. For a theorem credited to a source, the list follows only the references in its statement. '
            + ('The last element is the main result.' if elements[-1]['main'] else
               f"The main result is `{materials['main']}`. Other elements follow it."))
    if 'settles' in materials:
        note += f" The declaration that settles the root is `{materials['settles']}`."
    if any(element.get('outside') for element in elements):
        note += (' Elements marked as added for the draft enter this list only through draft requests. '
                 'The Lean proof of a cited theorem may also use them.')
    return note


def lean_form(element):
    """The Lean form of an element where a text is compared with it or looked for by it: the whole text of a
    definition, and the statement of a theorem. The index gives of a definition only its name, its arguments and
    its type ("lean"), which do not say what it defines."""
    return element['definition_text'] if element['kind'] == 'definition' else element['lean']


def names_sentence(element):
    """What an element names among the materials, as a sentence: what a statement mentions and what its proof names,
    or what a definition is defined from. A result from the literature is cited and not proved, and the materials do
    not follow its proof (extract), so of such a result only what its statement mentions is said."""
    if element['kind'] != 'statement':
        dependencies = sorted(set(element['mentions'] + element['uses']))
        return ('This definition uses ' + backquoted(dependencies) + '.' if dependencies else
                'This definition has no dependencies among the other elements.')
    statement = ('The statement uses ' + backquoted(element['mentions']) + '.' if element['mentions'] else
                 'The statement uses no other element.')
    if element['source']:
        return statement
    return statement + (' The proof uses ' + backquoted(element['uses']) + '.' if element['uses'] else
                        ' The proof uses no other element.')


def element_lines(element, users=True):
    """One element as lines of a text, from the line that gives its kind: the Lean form, what it names, its record.

    Without `users` the elements that name this one are left out; a brief says in its own way where an
    element is used."""
    lines = [f"{element['kind']} · weight: {element['weight']}"
             + (f" · short name: {element['short']}" if element['short'] else '')
             + role_mark(element) + (OUTSIDE if element.get('outside') else ''), '']
    if element['kind'] == 'definition':
        lines += ['```lean', element['definition_text'], '```', '']
    else:
        lines += ['```lean', 'theorem ' + element['lean'], '```', '']
    if element.get('outside'):
        lines += ['A draft request brought this element into the materials, either directly or through a declaration '
                  'that depends on it. Check what the element actually supplies.', '']
    if element['states']:
        lines += [f"This declaration gives another proof of the statement `{element['states']}`. "
                  "Check its standing below before using the argument.", '']
    if element['source']:
        lines += [f"The record attributes this result to the work with bibliography key `{element['source']}`.", '']
    if element['kind'] == 'statement':
        lines.append(f"Proof status at this revision: {STANDINGS[element['standing']]} · "
                     + ('settled' if element['settled'] else 'unsettled') + ' · '
                     + ('formal' if element['formal'] else 'not formal'))
        if not element['settled']:
            # What extract adds for such a statement. The method names these lines where it says that a proof which
            # review did not accept is not carried into the paper as it stands.
            if element['review_reason']:
                reason = ("The reviewer’s reason for withholding acceptance: " if element['standing'] == 'held'
                          else "The reviewer’s reason for not confirming the proof: ")
                lines.append(reason + collapsed(element['review_reason']))
            if element['settled_through']:
                one = len(element['settled_through']) == 1
                lines.append(('Another proof of this statement is marked settled' if one else
                              'Other proofs of this statement are marked settled')
                             + ' (' + backquoted(element['settled_through']) + '). '
                             'Check the list of elements to see which records are available here.')
    lines.append(names_sentence(element))
    lines += ([f"Other elements that use this declaration: {backquoted(element['used_by'])}."]
              if element['used_by'] and users else []) + ['']
    for title, key in RECORD:
        if element[key]:
            note = (f" (from the record of `{element['statement_from']}`)"
                    if key == 'statement' and element['statement_from'] != element['name'] else '')
            lines += [f'**{title}{note}.**', '', element[key], '']
    return lines


def summary_lines(element, users=True):
    """One element by what it says, as lines of a text: its kind, its Lean form, what it names, its description
    and its statement in words; for a result from the literature also what the record says of the source.

    It is the short form of element_lines, for a text that gives many elements and leaves their
    explanations and proofs to the files of the elements. `users` adds the elements that name this one."""
    lines = [f"{element['kind']} · weight: {element['weight']}"
             + (f" · short name: {element['short']}" if element['short'] else '')
             + role_mark(element) + (OUTSIDE if element.get('outside') else '')
             + (f" · another proof of the statement `{element['states']}`" if element['states'] else '')
             + (f" · a result taken from the literature, bibliography key `{element['source']}`" if element['source'] else ''),
             '', '```lean', element['definition_text'] if element['kind'] == 'definition' else 'theorem ' + element['lean'],
             '```', '']
    lines += [names_sentence(element)
              + (f" Other elements that use this declaration: {backquoted(element['used_by'])}." if users and element['used_by'] else ''),
              '']
    for title, key in RECORD:
        if element[key] and (key in ('description', 'statement') or (key == 'literature' and element['source'])):
            note = (f" (from the record of `{element['statement_from']}`)"
                    if key == 'statement' and element['statement_from'] != element['name'] else '')
            lines += [f'**{title}{note}.** ' + element[key].strip(), '']
    return lines


def bibliography_lines(materials):
    return ['## Bibliography', ''] + (['```bibtex', materials['bibliography'].strip(), '```']
                                      if materials['bibliography'].strip()
                                      else ['The canon has no bibliography. Omit citations from the paper.'])


def lean_names_note(materials):
    return (f"The recorded revision of the canon is {materials['revision']}. Each Lean name, "
            f"such as `{materials['main']}`, identifies a declaration and its record. These names stay outside the article.")


def render_materials(materials):
    """The materials as one text: everything the paper is written from. It is kept beside the paper.

    No session is given this text. The planning session receives the digest (render_digest), a writing
    session the brief of its section (render_brief), and both have the record of every element as a
    file of its own (record_files)."""
    lines = ['# Materials for the paper', '', lean_names_note(materials), '', *head_lines(materials),
             '## Elements and dependencies', '',
             order_note(materials), '',
             'A proof marked settled is accepted and has settled premises. The proof labels do not show whether '
             'a conflict with a proof of the negation excludes the statement as a premise for settlement.', '']
    for number, element in enumerate(materials['elements'], 1):
        lines += [f"### {number}. `{element['name']}`", '', *element_lines(element)]
    return '\n'.join(lines + bibliography_lines(materials)) + '\n'


def element_files(materials):
    """The file that holds the record of each element in the folder of a session, by the name of the element.

    The file is named after the element. Two names that a file system would not tell apart, because they
    differ only in the case of a letter or in a character that a file name cannot hold, receive a number."""
    files, taken = {}, set()
    for element in materials['elements']:
        base = re.sub(r'[^A-Za-z0-9_.-]', '_', element['name'])
        if sys.platform == 'win32' and base.partition('.')[0].upper() in WINDOWS_RESERVED:
            base = '_' + base
        name, number = base, 1
        while name.lower() in taken:
            number += 1
            name = f'{base}-{number}'
        taken.add(name.lower())
        files[element['name']] = f'elements/{name}.md'
    return files


def record_files(materials):
    """What a session that works from the records finds in its folder besides the files of its own task.

    `root.md` is the head of the materials (head_lines): the root and how it was settled, and the account of
    the problem as a whole. `elements/` holds the full record of every element, one file each, and
    `elements.md` lists them with their files."""
    files, note = element_files(materials), lean_names_note(materials)
    listed = ['# Elements and dependencies', '', note, '',
              order_note(materials) + ' Each entry gives the Lean name, kind, weight, short '
              'name if available and path to the full record.', '']
    found = {'root.md': '\n'.join(['# The root and the account of the problem', '', note, '',
                                    *head_lines(materials)]).rstrip('\n') + '\n'}
    for element in materials['elements']:
        listed.append(f"- `{element['name']}` · {element['kind']} · {element['weight']}"
                      + (f" · {element['short']}" if element['short'] else '')
                      + role_mark(element) + (OUTSIDE if element.get('outside') else '')
                      + f" · `{files[element['name']]}`")
        found[files[element['name']]] = '\n'.join([f"# `{element['name']}`", '', *element_lines(element)]).rstrip('\n') + '\n'
    found['elements.md'] = '\n'.join(listed) + '\n'
    return found


def render_digest(materials):
    """Summarise the argument and its dependencies for the planner.

    Include the full records for the main and settling declarations. For the other
    elements, give the locations and lengths of any explanations and written proofs.
    Flag proofs that lack either the settled or the formal label. Another declaration
    can settle a statement while the proof used here is still on hold.
    """
    files = element_files(materials)
    by_name = {element['name']: element for element in materials['elements']}
    main, chosen = by_name[settling(materials)], 'settles' in materials
    apart = [f"`{element['name']}`" for element in materials['elements']
             if element['kind'] == 'statement' and not (element['settled'] and element['formal'])]
    lines = ['# Digest of the materials for the paper', '', lean_names_note(materials), '',
             'Read the question and the full record of the settling result'
             + ('. Read the separate main theorem’s record too.' if chosen else '.')
             + ' The list that follows gives the statements, definitions and dependencies. Each entry tells you '
             'where to open the record and whether it includes an explanation or a proof in words. Trace the '
             'argument through those records before deciding how to divide it among writers.', '',
             ('Each theorem here has its own proof marked both settled and formal.' if not apart else
              'For the following declarations, the proof lacks one or both of the labels “settled” and “formal”: '
              + ', '.join(apart) + '. Read their full records before using their arguments. '
              'A different proof can settle the same statement.'), '',
             'The labels “settled” and “formal” describe individual proofs. They cannot tell you whether '
             'a conflict excludes a statement as a premise for settlement. Check the argument in the records.', '',
             *head_lines(materials),
             *(['## The main result of the paper, with its record in full', '', f"### `{materials['main']}`", '',
                *element_lines(by_name[materials['main']])] if chosen else []),
             '## The declaration that settles the root, with its record in full', '',
             f"### `{main['name']}`", '', *element_lines(main),
             '## Elements and dependencies', '',
             order_note(materials), '']
    for number, element in enumerate(materials['elements'], 1):
        lengths =[f'{title} in words: {len(element[key])} characters' if element[key] else f'no {title} in words'
                   for title, key in (('explanation', 'explanation'), ('proof', 'proof'))]
        lines += [f"### {number}. `{element['name']}`", '', *summary_lines(element),
                  f"Full record: `{files[element['name']]}` ({'; '.join(lengths)})."
                  + (' The full record also appears above.' if element['main'] or element.get('settles') else ''), '']
    return '\n'.join(lines + bibliography_lines(materials)) + '\n'


# ----------------------------------------------------------------------------- the plan

def replacement_shown(element, other, elements):
    """Look for a link between an omitted element and its replacement in the materials.

    For two definitions, look for a theorem whose statement dependencies include both. For a
    theorem, look for a direct proof dependency, a shared statement or a definition used in the
    statement. The planner judges whether the replacement works (check_plan)."""
    if element['kind'] == 'definition':
        return other['kind'] == 'definition' and any(
            e['kind'] == 'statement' and {element['name'], other['name']} <= set(e['mentions']) for e in elements.values())
    return (other['name'] in element['uses']  # the consequence a superseded statement left: its proof names the new one
            or (element['states'] or element['name']) == (other['states'] or other['name'])  # two proofs of one statement
            or (other['kind'] == 'definition' and other['name'] in element['mentions']))


def replacement_note(element, other, elements):
    """Report a missing link in the dependency lists or statement identities (replacement_shown)."""
    if replacement_shown(element, other, elements):
        return ''
    if element['kind'] == 'definition':
        return f" The dependency check did not confirm a link between this definition and `{other['name']}`."
    return (f" The direct proof dependencies listed for this element do not include `{other['name']}`. "
            'The materials do not link the two as proofs of one statement.')


def proof_place(item, element):
    """Where the proof of a numbered statement of a plan is written: a section id, 'cited', or None for a definition.

    `item` is the statement in the plan and `element` the element it states. Without "proof", or with null for
    it, the proof follows the statement, in the section that states it."""
    if element['kind'] != 'statement':
        return None
    return item.get('section') if item.get('proof') is None else item['proof']


def choice_problems(plan, keys):
    """The reasons the papers a plan chooses are not CHOSEN_PAPERS different keys of the collection."""
    chosen = plan.get('exemplars')
    if not isinstance(chosen, list) or not all(isinstance(key, str) for key in chosen):
        return [f'"exemplars" is an array of the keys of the {CHOSEN_PAPERS} papers chosen as writing models. '
                'Use distinct keys from the collection.']
    problems = []
    unknown = [key for key in chosen if key not in keys]
    if unknown:
        problems.append('"exemplars" names unknown keys in the collection: ' + ', '.join(unknown))
    repeated = sorted({key for key in chosen if chosen.count(key) > 1})
    if repeated:
        problems.append('"exemplars" names a paper more than once: ' + ', '.join(repeated))
    if len(chosen) != CHOSEN_PAPERS:
        problems.append(f'"exemplars" names {counted(len(chosen), "paper")}. Choose exactly {CHOSEN_PAPERS} different articles.')
    return problems


def proof_section(place):
    """Return just the section id. Older plans can have a section called 'cited' as well as citations."""
    return None if place == 'cited' else place


def check_plan(materials, plan, keys, *, prior=None):
    """The reasons the script cannot carry a plan out, as sentences for the next planning session.

    `keys` are the keys of the collection, from which the plan chooses its papers. A saved plan
    (`prior`) may keep its old section id so that existing parts, labels and draft formulas still match.

    Whether an element can be left unstated for another, or absorbed into a numbered statement, is
    a question of the mathematics, which the method puts to the planner. The plan is held only to
    what the script needs to carry it out: the replacement is another element that appears in the
    paper, and the target of an absorption is a numbered element or a section. Where the
    dependencies of the materials do not show the connection, the briefs say so (Layout.role)."""
    problems = []
    bad = problems.append
    elements = {e['name']: e for e in materials['elements']}
    if not isinstance(plan, dict):
        return ['plan.json holds one JSON object']
    for key in ('title', 'outline'):
        if not is_text(plan.get(key)):
            bad(f'Provide nonempty text for "{key}".')
    if 'short_title' in plan and not is_text(plan['short_title']):
        bad('If you include "short_title", provide a nonempty string.')
    keywords = plan.get('keywords', [])
    if not isinstance(keywords, list) or not all(is_text(word) and all(ord(char) < 128 for char in word) for word in keywords):
        bad('"keywords", when the plan has it, is an array of key words and phrases, each a nonempty text in ASCII')
        keywords = []
    problems += choice_problems(plan, keys)
    sections, statements, others = plan.get('sections'), plan.get('statements'), plan.get('others')
    for key, value in (('sections', sections), ('statements', statements), ('others', others)):
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            return problems + [f'Use an array of objects for "{key}".']
    if not sections:
        return problems + ['"sections" names at least the introduction']
    legacy = prior is not None and any(s.get('id') == 'cited' for s in prior['sections'])
    for section in sections:
        if not (isinstance(section.get('id'), str) and SECTION_ID.fullmatch(section['id'])) or section['id'] == 'abstract':
            bad(f"Replace section id {section.get('id')!r} with an id matching [a-z][a-z0-9-]* other than 'abstract' or 'cited'.")
        elif section['id'] == 'cited' and not legacy:
            bad("Rename section 'cited' and update its references. The proof value 'cited' calls for a citation "
                "in place of a proof.")
        elif sys.platform == 'win32' and section['id'].upper() in WINDOWS_RESERVED:
            bad(f"Rename section {section['id']!r} and update its references. Windows reserves this device name.")
        if not is_text(section.get('title')) or not is_text(section.get('content')):
            bad(f"section {section.get('id')!r} needs nonempty strings for \"title\" and \"content\"")
        # The writer of a section reads these papers whole, so the plan names them for every section.
        papers, chosen = section.get('exemplars'), plan.get('exemplars')
        if not (isinstance(papers, list) and len(papers) == SECTION_PAPERS and all(isinstance(key, str) for key in papers)
                and len(set(papers)) == SECTION_PAPERS and isinstance(chosen, list) and all(key in chosen for key in papers)):
            bad(f"section {section.get('id')!r}: \"exemplars\" names {SECTION_PAPERS} different papers. "
                'Use two distinct keys from the top-level "exemplars" array.')
    # One object has one notation, and the plan fixes it: a writer does not see how another section names an object.
    notation, symbols = plan.get('notation'), {}
    if not isinstance(notation, list) or not all(isinstance(entry, dict) and is_text(entry.get('symbol'))
                                                 and is_text(entry.get('meaning')) for entry in notation):
        bad('"notation" is an array of objects, each with a "symbol" and a "meaning"')
        notation = []
    for entry in notation:
        listed = entry.get('elements', [])
        if not isinstance(listed, list) or not all(isinstance(name, str) for name in listed):
            bad(f"notation {entry['symbol']}: \"elements\" is an array of the names of the definitions for this object. "
                'Use [] if the materials contain no definition for it.')
            continue
        for name in listed:
            if name not in elements or elements[name]['kind'] != 'definition':
                bad(f"notation {entry['symbol']}: {name!r} is not a definition in the supplied materials")
            elif name in symbols:
                bad(f'{name} is named in two entries of "notation". Keep it in just one entry.')
            else:
                symbols[name] = entry
    # A draft requests searches for sources. A carried plan may still list requests after the search.
    wanted, listed = plan.get('citations', []), set()
    if not isinstance(wanted, list) or not all(isinstance(entry, dict) for entry in wanted):
        bad('"citations", when the plan has it, is an array of objects, each with an "element", a "result" and a "reason"')
        wanted = []
    for entry in wanted:
        name = entry.get('element')
        if name not in elements or elements[name]['kind'] != 'statement':
            bad(f'citations: {name!r} does not name a theorem in the supplied materials')
        elif elements[name]['source']:
            bad(f"citations: {name} has the source {elements[name]['source']} in its record. "
                'Remove the request to find a source for this result.')
        elif name in listed:
            bad(f'citations: {name} is listed twice')
        elif not is_text(entry.get('result')) or not is_text(entry.get('reason')):
            bad(f'citations: {name} needs a "result" identifying the claim in the canon’s terms and a "reason" '
                'explaining why the paper needs a source.')
        listed.add(name)
    order = {section.get('id'): number for number, section in enumerate(sections)}
    if len(order) != len(sections):
        bad('two sections have the same id')
    # A formula that more than one section needs has one place and one label, which the plan fixes: the writers do
    # not see each other's text, so nothing else lets the second of them refer to the formula of the first.
    displays, shared = plan.get('displays', []), set()
    if not isinstance(displays, list) or not all(isinstance(entry, dict) for entry in displays):
        bad('"displays", when the plan has it, is an array of objects, each with "label", "section", "element", '
            '"formula" and "used_in"')
        displays = []
    for entry in displays:
        label, owner, users = entry.get('label'), entry.get('section'), entry.get('used_in')
        if not isinstance(owner, str) or owner not in order:
            bad(f'displays: {label!r}: "section" must identify the section that displays the formula')
            continue
        if not (isinstance(label, str) and LABEL_FORM.fullmatch(label) and label.startswith(f'eq:{owner}-')
                and label not in shared):
            bad(f'displays: check that the label {label!r} begins with eq:{owner}- and is unique. '
                'Use lowercase letters, digits and hyphens after the prefix.')
        shared.add(label)
        if not isinstance(entry.get('element'), str) or entry['element'] not in elements:
            bad(f"displays: {label!r}: \"element\" must name the element that states the formula")
        if not is_text(entry.get('formula')):
            bad(f'displays: {label!r}: "formula" must give the formula in LaTeX')
        if not (isinstance(users, list) and users and all(isinstance(user, str) and user in order
                                                           and order[user] > order[owner] for user in users)):
            bad(f'displays: {label!r}: in "used_in", list the ids of the later sections that refer to the formula. '
                f'At least one section after {owner} must use it.')
    # The titles stand in the manuscript as the plan has them, and a repair keeps the plan. A Lean name or the
    # word Lean in a title is therefore reported here, where a planning session can still change it. So is a
    # character that is not ASCII in the title of the paper, in its short title or in the title of a section. The
    # machine checks of the manuscript report such a character in the title of the paper as they do in a part
    # (machine_findings) and do not look at the other two, where TeX can fail on it; no repair session can change
    # any of the three.
    pattern = identifier_pattern(materials['identifiers'])
    titles = [('the title', plan.get('title')), ('the short title', plan.get('short_title'))] \
        + [(f"the title of section {s.get('id')!r}", s.get('title')) for s in sections] \
        + [('"keywords"', word) for word in keywords]
    for where, title in titles:
        if is_text(title):
            for key in cited_keys(uncommented(title)):
                if key not in materials['bibliography_keys']:
                    bad(f"{where} cites {key!r}, which is missing from references.bib")
            plain = visible_names(title)
            found = sorted({m[0] for m in pattern.finditer(plain)} | {m[0] for m in LEAN_WORDS.finditer(plain)})
            if found:
                bad(f'{where} has ' + ', '.join(found) + '. Remove references to Lean, Mathlib and canon '
                    'declarations (method, section "Presenting the mathematics without the software")')
    for where, title in titles[:2 + len(sections)]:  # the title, the short title and the titles of the sections
        strange = sorted({char for char in title if ord(char) > 127}) if is_text(title) else []
        if strange:
            bad(f'{where} must use ASCII. Write these characters with LaTeX commands: '
                + ' '.join(strange))
    placed = {}
    for item in statements + others:
        name = item.get('element')
        if name not in elements:
            bad(f'{name!r} is not in the supplied materials')
        elif name in placed:
            bad(f'{name} appears twice in the plan')
        else:
            placed[name] = item
    missing = [name for name in elements if name not in placed]
    if missing:
        bad('the plan omits these elements: ' + ', '.join(missing))
    if problems:
        return problems
    numbered = {item['element']: number for number, item in enumerate(statements)}
    labels = set()
    for number, item in enumerate(statements):
        name, element = item['element'], elements[item['element']]
        kind, label, section = item.get('kind'), item.get('label'), item.get('section')
        if kind not in NUMBERED:
            bad(f'{name}: "kind" is one of ' + ', '.join(NUMBERED))
        elif (kind == 'definition') != (element['kind'] == 'definition'):
            bad(f"{name} is a {element['kind']}. In the plan, a definition is numbered as a definition. "
                'For a statement, choose theorem, proposition, lemma or corollary.')
        if (isinstance(label, str) and LABEL_FORM.fullmatch(label)
                and not label.startswith(('sec:', 'eq:', 'subsec:')) and label not in labels):
            labels.add(label)
        else:
            bad(f'{name}: replace "label" {label!r} with a unique label matching [a-z]+:[a-z0-9-]+. '
                'The command reserves sec: for sections, eq: for equations and subsec: for subsections.')
        if section not in order:
            bad(f'{name}: "section" {section!r} is not the id of a section')
            continue
        if number and order.get(statements[number - 1].get('section'), 0) > order[section]:
            bad(f'{name}: list the numbered statements in manuscript order, section by section, in "statements".')
        proof = proof_place(item, element)
        if element['kind'] == 'definition' and item.get('proof') is not None:
            bad(f'{name} is a definition and has no "proof"')
        if element['source'] and element['kind'] == 'statement' and proof != 'cited':
            bad(f'{name} is taken from the literature. Set "proof" to "cited".')
        if proof == 'cited' and not element['source']:
            bad(f'{name} has no source designated in its record. Assign a proof instead of using "cited".')
        if proof not in (None, 'cited') and (proof not in order or order[proof] < order[section]):
            bad(f'{name}: replace "proof" {proof!r} with the id of this section or a later one')
        if element['weight'] == 'step' and not is_text(item.get('reason')):
            bad(f'{name} has the weight step and is numbered. Explain why in "reason".')
    for item in others:
        name, element, treatment = item['element'], elements[item['element']], item.get('treatment')
        if treatment == 'absorbed':
            into = item.get('into')
            if not isinstance(into, list) or not into:
                bad(f'{name}: list at least one numbered element or section id in "into"')
            for target in into if isinstance(into, list) else []:
                if target in order:
                    continue
                if target not in numbered:
                    bad(f'{name} is absorbed into {target!r}, which is neither a numbered element nor a section id')
        elif treatment == 'cited':
            if not element['source']:
                bad(f'{name} has no source designated in its record for a direct citation.')
            if item.get('section') not in order:
                bad(f'{name}: "section" must identify the section that cites this result')
        elif treatment == 'not_stated':
            other = item.get('by')
            if other not in elements or other == name or placed[other].get('treatment') == 'not_stated':
                bad(f'{name}: "by" must name a different element that appears in the paper in its place')
        else:
            bad(f'{name}: "treatment" is absorbed, cited or not_stated')
        if (element['weight'] == 'unit' or treatment == 'not_stated') and not is_text(item.get('reason')):
            bad(f'{name}: a unit that is not numbered and an element that is not stated need a "reason"')
    main = materials['main']
    leading = next((number for number, item in enumerate(statements) if item.get('kind') != 'definition'), None)
    if main not in numbered or statements[numbered[main]].get('kind') != 'theorem' \
            or statements[numbered[main]].get('section') != sections[0]['id'] or leading != numbered[main]:
        bad(f'state the main result {main} as a theorem in the first section, before every other theorem, '
            'proposition, lemma and corollary')
    # When the paper is built around another theorem than the one that settles the root, what that one states still
    # stands in the paper with its exact statement: the root, or its negation when the root was refuted.
    if 'settles' in materials and materials['settles'] not in numbered:
        bad(f"Give `{materials['settles']}`, the declaration that settles the root, its own number. "
            f'State {settled_words(materials)[0]} exactly, as a corollary of {main} or a separate theorem.')
    if problems:
        return problems
    passes = lambda name: name not in numbered
    for number, item in enumerate(statements):
        name, proof = item['element'], proof_place(item, elements[item['element']])
        for needed in sorted(reached(elements, name, ('mentions',), passes) & set(numbered)):
            if numbered[needed] > number:
                bad(f'{name} is stated before {needed}, which its statement mentions. Introduce {needed} first.')
        if proof in (None, 'cited'):
            continue
        for needed in sorted(reached(elements, name, through=passes) & set(numbered)):
            where = statements[numbered[needed]]
            late = order[where['section']] > order[proof] if proof != item['section'] else numbered[needed] > number
            if late:
                bad(f'the proof of {name} comes before the statement of {needed}, which it rests on. State {needed} first.')
    if problems:
        return problems
    # The layout identifies definitions shared by several sections.
    layout = Layout(materials, plan)
    for name, element in elements.items():
        met = layout.sections_of(name)
        if element['kind'] == 'definition' and name not in symbols and len(met) > 1 \
                and placed[name].get('treatment') != 'not_stated':
            bad('Sections ' + ', '.join(met) + f' share the definition {name}. '
                'Give its symbol or name and meaning in "notation" and list the definition under "elements" there.')
    return problems


class Layout:
    """Where a plan puts each element of the materials, section by section; the plan has passed check_plan.

    A section's own elements are those the plan has it state, prove, absorb or cite. `full` are the
    elements whose whole record the writer of a section is given, and `cited` those it is given by
    their statements: the elements of other sections that the first ones name."""

    def __init__(self, materials, plan):
        self.plan, self.main = plan, materials['main']
        self.elements = {element['name']: element for element in materials['elements']}  # in dependence order
        self.files = element_files(materials)
        self.numbered = {item['element']: item for item in plan['statements']}
        self.others = {item['element']: item for item in plan['others']}
        self.ids = [section['id'] for section in plan['sections']]
        self.symbols = {name: entry for entry in plan.get('notation') or [] for name in entry.get('elements') or []}
        own = {sid: set() for sid in self.ids}
        for name in self.elements:
            for sid in self.homes(name):
                own[sid].add(name)
        self.own, self.full, self.cited = {}, {}, {}
        for number, sid in enumerate(self.ids):
            # An element that the paper does not state is written nowhere, so it has no section. A section whose
            # elements name it has its record, with the element that stands in its place.
            self.spread(own[sid], sid, lambda name: self.treatment(name) == 'not_stated')
            # A step that another section absorbs has no number by which this section could refer to it. Where a
            # proof of this section uses it, its content is written at that place, so the record is given in full.
            full = set(own[sid])
            self.spread(full, sid, lambda name: self.treatment(name) == 'absorbed' and self.elements[name]['kind'] == 'statement')
            if number == 0:
                # The introduction outlines the proof from the explanations of the main result and of what its
                # proof names directly (method, section "The components of the paper").
                self.drawn = set(self.elements[self.main]['uses']) - full
                full |= self.drawn
            cited = {used for name in full for used in self.named(name, sid)} - full
            self.own[sid], self.full[sid], self.cited[sid] = ([name for name in self.elements if name in chosen]
                                                              for chosen in (own[sid], full, cited))

    def named(self, name, sid):
        """What the writer of a section meets through an element: what its statement mentions and its proof names.

        Where the section does not write the proof, because the plan puts it into another section or the
        result is cited, the writer meets only what the statement mentions."""
        element = self.elements[name]
        item = self.numbered.get(name) or self.others[name]
        if name in self.numbered:
            proof = self.proof_of(item)
            elsewhere = proof is not None and proof_section(proof) != sid
        else:
            elsewhere = item['treatment'] == 'cited'
        return element['mentions'] + ([] if elsewhere else element['uses'])

    def spread(self, names, sid, wanted):
        """Add to `names` the elements that its members name and that `wanted` accepts, and those that these name."""
        pending = list(names)
        while pending:
            for used in self.named(pending.pop(), sid):
                if used not in names and wanted(used):
                    names.add(used)
                    pending.append(used)

    def treatment(self, name):
        return 'numbered' if name in self.numbered else self.others[name]['treatment']

    def proof_of(self, item):
        """Where the proof of a numbered statement of this plan is written (proof_place)."""
        return proof_place(item, self.elements[item['element']])

    def hosts(self, name, target):
        """The sections in which an element absorbed into `target` is written: the section itself, or those of a numbered element.

        A step is written into the proof of the numbered statement that absorbs it. A definition is
        also needed where that statement is stated."""
        if target in self.ids:
            return [target]
        host = self.numbered[target]
        proof = self.proof_of(host)
        if proof in (None, 'cited'):
            return [host['section']]
        return [host['section'], proof] if self.elements[name]['kind'] == 'definition' and proof != host['section'] else [proof]

    def homes(self, name):
        """The sections in which the plan has an element written: stated, proved, absorbed or cited."""
        if name in self.numbered:
            item = self.numbered[name]
            proof = self.proof_of(item)
            return [item['section']] + ([proof] if proof not in (None, 'cited', item['section']) else [])
        item = self.others[name]
        if item['treatment'] == 'cited':
            return [item['section']]
        if item['treatment'] == 'absorbed':
            return list(dict.fromkeys(sid for target in item['into'] for sid in self.hosts(name, target)))
        return []

    def called(self, name):
        item = self.numbered[name]
        return f"{item['kind']} `{item['label']}`"

    def sections_of(self, name):
        """The sections whose writers meet an element: in the record they have in full, or by its statement."""
        return [sid for sid in self.ids if name in self.full[sid] or name in self.cited[sid]]

    def placement(self, name):
        """Where the paper has an element, in words for a writer of another section."""
        if name in self.numbered:
            item = self.numbered[name]
            proof = self.proof_of(item)
            return (f"{self.called(name)}, stated in section `{item['section']}`"
                    + (' with a citation in place of a proof' if proof == 'cited'
                       else f' and proved in section `{proof}`' if proof not in (None, item['section']) else ''))
        item = self.others[name]
        if item['treatment'] == 'cited':
            return (f"unnumbered result cited in the text of section `{item['section']}` "
                    f"from `{self.elements[name]['source']}`")
        if item['treatment'] == 'absorbed':
            verb = 'definition' if self.elements[name]['kind'] == 'definition' else 'step'
            places = []
            for target in item['into']:
                if target in self.ids:
                    places.append(f'in the running text of section `{target}`')
                    continue
                host = self.numbered[target]
                proof = self.proof_of(host)
                if self.elements[name]['kind'] == 'statement' and proof not in (None, 'cited', host['section']):
                    places.append(f"in the proof of {self.called(target)} in section `{proof}`")
                else:
                    places.append(f"with {self.called(target)} (used in section `{'`, `'.join(self.hosts(name, target))}`)")
            return f'unnumbered {verb} ' + ' and '.join(places)
        return f"the plan substitutes `{item['by']}` for this element ({self.placement(item['by'])})"

    def role(self, name, sid):
        """What a section does with an element whose record it has in full, as a sentence for its writer."""
        if name in self.numbered:
            item = self.numbered[name]
            proof = self.proof_of(item)
            if item['section'] == sid:
                return (f'The plan assigns {self.called(name)} to this section.'
                        + ('' if proof is None else ' Cite its source in place of a proof.' if proof == 'cited'
                           else ' The proof follows immediately.' if proof == sid else f' Section `{proof}` gives the proof.'))
            if proof_section(proof) == sid:
                return f"This section gives the proof of {self.called(name)}, stated in section `{item['section']}`."
        else:
            item = self.others[name]
            if item['treatment'] == 'cited' and item['section'] == sid:
                return 'The plan calls for a citation in the running text, without a numbered statement.'
            if item['treatment'] == 'not_stated':
                return (f"The plan substitutes `{item['by']}` for this element ({self.placement(item['by'])}). "
                        'Use the replacement in any proof that relied on the omitted result. Explain how the '
                        'needed case follows unless it is immediate.'
                        + replacement_note(self.elements[name], self.elements[item['by']], self.elements))
            here = [target for target in item.get('into', []) if sid in self.hosts(name, target)]
            if here:
                # An object is defined once: where the plan writes a definition into several sections, in the first.
                homes = sorted(self.homes(name), key=self.ids.index)
                once = ('' if self.elements[name]['kind'] != 'definition' or len(homes) < 2
                        else ' This section defines the object before later sections use it.' if homes[0] == sid
                        else f' Section `{homes[0]}` defines the object. This section uses the shared notation '
                             'without repeating the definition.')
                places = ['the running text' if target == sid else
                          ('the proof of ' if self.elements[name]['kind'] == 'statement'
                           and self.proof_of(self.numbered[target]) == sid else '') + self.called(target) for target in here]
                role = 'The plan includes this element in ' + ' and '.join(places) + ' without a separate number.' + once
                # The plan can absorb an element into a statement whose Lean proof does without it. The writer then
                # has no dependency to go by, and is told so.
                apart = [self.called(target) for target in here
                         if target in self.numbered and name not in reached(self.elements, target)]
                if apart:
                    role += (' The dependencies traced for the paper do not connect ' + ' or '.join(apart)
                             + ' to this element.')
                element = self.elements[name]
                if element['kind'] == 'statement' and element['source']:
                    role += f" Cite `{element['source']}` at the point of use in place of a proof."
                return role
        reason = ('The Lean proof of the main result uses this declaration directly. '
                  'The introduction writer receives this record to help outline the argument.'
                  if sid == self.ids[0] and name in self.drawn else
                  'This step has no number. Any proof here that needs the step must give the argument at the point of use.')
        return f'Planned location: {self.placement(name)}. {reason}'

    def used_elsewhere(self, name, sid):
        """Where to check uses in other sections. A statement and its proof can appear in different sections."""
        places = []
        for user in self.elements[name]['used_by']:
            if user in self.numbered:
                item = self.numbered[user]
                proof = self.proof_of(item)
                where = []
                if proof is None or name in self.elements[user]['mentions']:
                    where.append((self.called(user), item['section']))
                if name in self.elements[user]['uses'] and proof not in (None, 'cited'):
                    where.append((self.called(user), proof))
            elif self.others[user]['treatment'] == 'absorbed':
                where = [('the running text', target) if target in self.ids else (self.called(target), host)
                         for target in self.others[user]['into'] for host in self.hosts(user, target)]
            else:
                where = []
            places += [f'{what} (section `{section}`)' for what, section in where if section != sid]
        return list(dict.fromkeys(places))

    def known_as(self, name):
        """The notation of the plan for an element, as a sentence, or nothing."""
        entry = self.symbols.get(name)
        return [f"Shared notation: {entry['symbol'].strip()} denotes {entry['meaning'].strip().rstrip('.')}."] if entry else []

    def by_statement(self, name):
        """An element under its name by what it says, as lines of a text that leaves its explanation and its proof to
        its file: where the paper has it, the notation of the plan for it, the file of its record, and its summary."""
        return [f'### `{name}`', '',
                ' '.join([f'Planned location: {self.placement(name)}.'] + self.known_as(name)
                         + [f'Full record: `{self.files[name]}`.']), '', *summary_lines(self.elements[name], users=False)]

    def assignment(self, sid):
        """What the plan puts into one section, as lines for the session that writes it."""
        lines = []
        for item in self.plan['statements']:
            proof = self.proof_of(item)
            if item['section'] == sid:
                tail = ('' if proof is None else ' Cite the source in place of a proof.' if proof == 'cited'
                        else ' Give the proof immediately afterwards.' if proof == sid else f' Section `{proof}` gives the proof.')
                lines.append(f"- State `{item['element']}` as {self.called(item['element'])}.{tail}")
            elif proof_section(proof) == sid:
                lines.append(f"- proved here: {self.called(item['element'])} (`{item['element']}`), stated in section `{item['section']}`. "
                             'Include the steps the plan assigns to this proof.')
        for item in self.plan['others']:
            if item['treatment'] == 'cited' and item['section'] == sid:
                lines.append(f"- cited in the running text: `{item['element']}`")
            into = item.get('into', []) if item['treatment'] == 'absorbed' else []
            if sid in into:
                lines.append(f"- written into the running text: `{item['element']}`")
            hosts = [self.called(target) for target in into if target not in self.ids and sid in self.hosts(item['element'], target)]
            if hosts:
                lines.append(f"- absorbed into {' and '.join(hosts)}: `{item['element']}`")
        lines = lines or ['- the plan places no element in this section']
        for name in self.own[sid]:
            if self.treatment(name) == 'not_stated':
                lines.append(f"- stated nowhere in the paper: `{name}`; `{self.others[name]['by']}` stands in its place")
        return lines


def drafted_lines(plan, section, draft):
    """The statements and the formulas of one section as a draft has them, as lines of its brief; none without them.

    A prepared draft can still include unchecked text. The writer checks it against the current elements. A statement belongs to the
    section that states it now, which the plan says; a formula to the section it was drafted for."""
    stated = {item['label']: item for item in plan['statements'] if item['section'] == section['id']}
    statements = [entry for entry in draft.get('statements', [])
                  if entry.get('label') in stated and not entry.get('cut') and is_text(entry.get('text'))]
    formulas = [entry for entry in draft.get('formulas', [])
                if entry.get('section') == section['id'] and not entry.get('cut') and is_text(entry.get('text'))]
    if not statements and not formulas:
        return []
    lines = ['## Draft statements and formulas', '',
             'When writing this section, use the draft passages below in the notation of the current plan. Check each '
             'against its current element. Preserve the content of a supported draft, including all hypotheses, '
             'quantifiers and ranges. You can adjust the wording to fit the sentence. If the draft differs from the current element, follow '
             'the element for a numbered statement and omit unsupported claims.\n\nDuring repair, work from the current '
             'manuscript. A draft passage can predate a correction, a cut or a change of notation. Do not reinstate '
             'it just because it appears here.', '']
    for entry in statements:
        item = stated[entry['label']]
        lines += [f"- {item['kind']} `{entry['label']}`, from `{item['element']}`:", '',
                  *('  ' + line for line in entry['text'].strip().splitlines()), '']
    # A formula stays with its draft section. A proof can move or disappear when the plan changes.
    # Only a proof still assigned here can host the display here.
    proved = {item['label'] for item in plan['statements'] if item['kind'] != 'definition'
              and proof_section(item.get('proof') or item['section']) == section['id']}
    if formulas:
        lines += ['The sketch uses a label to identify each formula during comparison. '
                  'In the manuscript, keep the label the current plan assigns to each shared formula in `displays`. '
                  'If the formula is local to this section, label and number it only if you refer to it here. '
                  'Keep a supported formula even when you display it without a number.', '']
    for entry in formulas:
        where = f"in the proof of `{entry['host']}`" if entry.get('host') in proved else 'in the running text'
        states = (f", to check against `{entry['element']}`" if is_text(entry.get('element')) else '')
        lines += [f"- formula with draft label `{entry.get('label')}`, {where}{states}:", '',
                  *('  ' + line for line in entry['text'].strip().splitlines()), '']
    return lines


def display_lines(plan, section):
    """The displayed formulas that several sections use, as lines of the brief of one section; none when it has none.

    The plan gives each such formula one section that displays it and one label (check_plan). The
    brief tells the section that owns a formula to display it under that label, and every section
    that uses it to refer to it and not to display it again."""
    sid = section['id']
    own = [entry for entry in plan.get('displays') or [] if entry['section'] == sid]
    used = [entry for entry in plan.get('displays') or [] if sid in entry['used_in']]
    if not own and not used:
        return []
    lines = ['## Displayed formulas that several sections use', '',
             'Check each formula against its named element, including the hypotheses and notation. The plan '
             'assigns a label and a section but cannot guarantee that the formula follows. The assigned section '
             'displays the supported result once. Later sections use `\\eqref` only where its conditions hold.', '']
    for entry in own:
        one = len(entry['used_in']) == 1
        lines += [f"- This section displays the formula below with `\\label{{{entry['label']}}}`. "
                  f"Check it against `{entry['element']}`. The " + ('section ' if one else 'sections ')
                  + ', '.join(f'`{user}`' for user in entry['used_in']) + (' refers' if one else ' refer') + ' to it:', '',
                  *('  ' + line for line in entry['formula'].strip().splitlines()), '']
    for entry in used:
        lines += [f"- Section `{entry['section']}` is to display the formula below. Check it against "
                  f"`{entry['element']}` before referring to it as `\\eqref{{{entry['label']}}}`:", '',
                  *('  ' + line for line in entry['formula'].strip().splitlines()), '']
    return lines


def instance_lines(section, draft, layout, keys):
    """Proposed applications of general theorems in the brief for one section.

    The draft carries these under "instances" (read_draft). The brief gives each to the section that writes
    the proof of the result, or into whose proofs the plan absorbs it. `keys` are the keys of the
    bibliography; a theorem whose work is not in it cannot be cited and is left out."""
    sid, found = section['id'], []
    for entry in draft.get('instances') or []:
        name = entry.get('element')
        if entry.get('key') not in keys:
            continue
        if name in layout.numbered and proof_section(layout.proof_of(layout.numbered[name])) == sid:
            found.append((layout.called(name) + f', which states `{name}`', entry))
        elif name in layout.others and layout.treatment(name) == 'absorbed' and sid in layout.homes(name):
            found.append((f'`{name}`, absorbed in this section', entry))
    if not found:
        return []
    lines = ['## Applying a general theorem from the literature', '',
             'The section "Results from the literature" in `paper-method.md` explains how to assess these proposals.', '']
    for what, entry in found:
        lines += [f"- {what}. Proposed source: `\\cite[{collapsed(entry['where'])}]{{{entry['key']}}}`.", '',
                  '  General theorem: ' + collapsed(entry['states']), '',
                  '  Proposed substitution: ' + collapsed(entry['specialisation']), '']
    return lines


def render_brief(materials, plan, section, layout=None, draft=None):
    """brief.md: what the session that writes or repairs one section works from, made from the plan and the materials.

    It holds the section's part of the plan and what of the plan every section needs; the records in
    full of the section's own elements, in dependence order; and, by their statements, the elements of
    other sections that those name, each with the place where the paper has it and the notation under
    which the paper knows it. With `draft`, the draft that the paper is written from, it also holds
    the statements and the formulas of the section as they were drafted (drafted_lines) and the
    proposed applications of general theorems in this section (instance_lines)."""
    layout = layout or Layout(materials, plan)
    sid, elements = section['id'], layout.elements
    full, cited = layout.full[sid], layout.cited[sid]
    lines = [f"# Brief for the section \"{section['title'].strip()}\"", '',
             f"Section `{sid}` · research revision {materials['revision']}. "
             f"Use Lean names such as `{materials['main']}` to find records in `elements.md`. "
             'Keep these identifiers out of the article.', '',
             '## The paper', '', 'Title: ' + plan['title'].strip(), '',
             *([f"The paper presents `{materials['main']}` as its main result ({layout.called(materials['main'])}). "
                f"A separate declaration, `{materials['settles']}`, settles the root in Lean. "
                f"The paper presents it as {layout.called(materials['settles'])}. "
                f"If you state that result here, check whether it {settled_words(materials)[1]}. "
                "Read the question in `root.md` for this comparison. "
                "Compare the main theorem with its own declaration.", '']
               if 'settles' in materials else []),
             '### Proof strategy and main difficulty', '',
             plan['outline'].strip(), '',
             'The sections below appear in manuscript order. Refer to a section as `Section~\\ref{sec:<id>}`.', '']
    for number, other in enumerate(plan['sections'], 1):
        lines.append(f"{number}. `{other['id']}`, \"{other['title'].strip()}\"" + (' (this section)' if other['id'] == sid else '')
                     + ': ' + collapsed(other['content']))
    lines += ['', '## The notation', '']
    if plan.get('notation'):
        lines += ['Use these symbols and names consistently throughout the paper.', '']
        lines += [f"- {entry['symbol'].strip()}: {collapsed(entry['meaning'])}"
                  + (f" (defined by {backquoted(entry['elements'])})" if entry.get('elements') else '')
                  for entry in plan['notation']]
    else:
        lines.append('The plan specifies no shared notation.')
    lines += ['', '## The numbered statements of the paper', '',
              'Use these labels and kinds for references. A short name or description helps locate a result. '
              'For the precise claim, read the element and check any version already in the manuscript.', '']
    for item in plan['statements']:
        element, proof = elements[item['element']], layout.proof_of(item)
        lines.append(f"- {layout.called(item['element'])} · section `{item['section']}`"
                     + (' · cited, not proved' if proof == 'cited' else f' · proved in section `{proof}`'
                        if proof not in (None, item['section']) else '')
                     + f" · {element['short'] or collapsed(element['description'] or '')} · `{item['element']}`")
    lines += ['', '## Assignments for this section', '', *layout.assignment(sid), '',
              *display_lines(plan, section),
              *(drafted_lines(plan, section, draft)
                + instance_lines(section, draft, layout, materials['bibliography_keys']) if draft else []),
              '## The records in full', '',
              f"The records below cover {counted(len(full), 'element')} in dependency order. "
              'The first paragraph under each name explains how this section uses the element.' if full else
              'The plan assigns no full records to this section. Use `elements.md` to find any records you need.', '']
    for name in full:
        # Of a statement that this section states, the writer says what it is for: where the paper uses it.
        users = layout.used_elsewhere(name, sid) if name in layout.numbered and layout.numbered[name]['section'] == sid else []
        lines += [f'### `{name}`', '', ' '.join([layout.role(name, sid)] + layout.known_as(name)
                                              + (['Check how this result is used in ' + ', in '.join(users) + '.'] if users else [])),
                  '', *element_lines(elements[name], users=False)]
    lines += ['## Dependencies on other sections', '']
    if cited:
        lines += ['For each dependency below, the summary gives the planned location, any agreed notation '
                  'and a path to the full record. Refer to numbered statements by kind and label.', '']
    else:
        lines += ['The plan lists no further dependencies for this section.', '']
    for name in cited:
        lines += layout.by_statement(name)
    return '\n'.join(lines).rstrip('\n') + '\n'


def render_records(materials, names, layout):
    """records.md for a comparison: the records in full of the elements `names`, and what their statements mention."""
    elements = layout.elements
    chosen = [name for name in elements if name in names]
    mentioned = [name for name in elements
                 if name not in names and any(name in elements[other]['mentions'] for other in chosen)]
    lines = ['# Records for the comparison', '', lean_names_note(materials), '',
             f"## Full records for {counted(len(chosen), 'element')} in `statements.json`", '']
    for name in chosen:
        lines += [f'### `{name}`', '', *layout.known_as(name), *([''] if name in layout.symbols else []),
                  *element_lines(elements[name])]
    lines += ['## Dependencies of the assigned statements', '']
    if mentioned:
        lines += ['For each dependency, the summary gives the statement, planned location, any agreed notation '
                  'and a path to the full record.', '']
    else:
        lines += ['These statements refer to no elements outside the assignment.', '']
    for name in mentioned:
        lines += layout.by_statement(name)
    return '\n'.join(lines).rstrip('\n') + '\n'


def render_section_records(materials, section, layout):
    """Use the current layout, which can differ from the one the writer used before a revision."""
    elements, full = layout.elements, layout.full[section['id']]
    lines = [f"# The records for the section \"{section['title'].strip()}\"", '', lean_names_note(materials), '',
             f"## Full records for {counted(len(full), 'element')} in the section plan", '',
             'The first paragraph under each name describes the plan for the writer. An absorbed element has no '
             'number of its own. When the plan assigns a step to a theorem, look for the step in its proof, which may be in a '
             'later section. Read the manuscript to check what it actually says.', '']
    for name in full:
        lines += [f'### `{name}`', '', ' '.join([layout.role(name, section['id'])] + layout.known_as(name)), '',
                  *element_lines(elements[name], users=False)]
    rest = [name for name in elements if name not in full]
    lines += ['## Summaries of the remaining elements', '']
    if rest:
        lines += [f"The list below covers {counted(len(rest), 'element')}. "
                  'Each summary gives the planned location, any agreed notation and a path to the full record.', '']
    else:
        lines += ['All the records appear in full above.', '']
    for name in rest:
        lines += layout.by_statement(name)
    return '\n'.join(lines).rstrip('\n') + '\n'


def part_homes(plan):
    """The section that each part goes with, by the name of the part: a section goes with itself, and the abstract
    with the first section, whose sessions write, repair and compare it."""
    return {'abstract': plan['sections'][0]['id'], **{section['id']: section['id'] for section in plan['sections']}}


def running_text(plan, parts, spans):
    """What of each part the comparison of the running text is made on, by the id of the section it belongs to.

    The running text of a part is its text outside the numbered statements and outside the proof
    environments. It is given paragraph by paragraph, each with the lines of paper.tex it occupies; a
    paragraph that a statement or a proof interrupts is given in the pieces that stand outside them.
    Beside it stand the displayed formulas inside a proof that carry a label to which text outside that
    proof refers: such a formula is used as a result, so it is held to the elements as a statement is.
    The abstract is running text throughout, and it goes with the first section, as in a repair."""
    texts = {name: uncommented('\n'.join(part_lines(parts[name]))) for name, _, _ in spans}

    def references(text):
        return (target.strip() for match in REF.finditer(text) for target in match[1].split(','))

    total = Counter(target for text in texts.values() for target in references(text))
    first = {name: start for name, start, _ in spans}
    home = part_homes(plan)
    found = {section['id']: [] for section in plan['sections']}

    def span(a, b):
        return str(a) if a == b else f'{a} to {b}'

    for name, text in texts.items():
        proofs = [match.span() for match in PROOF_ENVIRONMENT.finditer(text)]
        # The characters of the statements and the proofs are blanked. A line on which nothing is left ends a
        # passage, as an empty line does.
        shown = list(text)
        for start, end in proofs + [match.span() for match in ENVIRONMENT.finditer(text)]:
            shown[start:end] = [char if char == '\n' else '\0' for char in text[start:end]]
        passage = []
        for index, line in enumerate(''.join(shown).split('\n') + ['']):
            visible = line.replace('\0', '').rstrip()
            if uncommented(visible).strip():
                passage.append((first[name] + index, visible))
            elif passage:
                found[home[name]].append({'kind': 'running text', 'part': name,
                                          'lines': span(passage[0][0], passage[-1][0]),
                                          'text': '\n'.join(visible for _, visible in passage)})
                passage = []
        for start, end in proofs:
            inside = Counter(references(text[start:end]))
            for display in DISPLAY.finditer(text, start, end):
                labels = [label for label in LABEL.findall(display[0]) if total[label] > inside[label]]
                if labels:
                    found[home[name]].append({
                        'kind': 'formula of a proof, referred to from outside that proof', 'part': name,
                        'lines': span(first[name] + text.count('\n', 0, display.start()),
                                      first[name] + text.count('\n', 0, display.end())),
                        'labels': labels, 'text': display[0]})
    for entries in found.values():
        # The abstract first, then the section in the order of its lines.
        entries.sort(key=lambda entry: (entry['part'] != 'abstract', int(entry['lines'].split()[0])))
        for number, entry in enumerate(entries, 1):
            entry['entry'] = number
    return found


def named_part(plan, value):
    """The part that a reader names as the section of a finding, or None when it names none.

    A reader is asked for the label that follows the heading of the section, such as `sec:proof`, or
    for `abstract`. The id alone, the number of the section and its title are understood as well."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = collapsed(str(value))
    text = re.sub(r'^(?:section\s+|sec:)', '', text, flags=re.I).strip().lower()
    ids = [section['id'] for section in plan['sections']]
    if text == 'abstract' or text in ids:
        return text
    if text.isdigit():
        try:
            number = int(text)
        except ValueError:
            return None
        return ids[number - 1] if 1 <= number <= len(ids) else None
    titles = [collapsed(section['title']).lower() for section in plan['sections']]
    return ids[titles.index(text)] if text and titles.count(text) == 1 else None


# ----------------------------------------------------------------------------- the manuscript

def uncommented(text):
    # Pairs of backslashes leave the percent sign free to start a comment.
    return re.sub(r'(?<!\\)((?:\\\\)*)%.*', r'\1', text)


TEX_SPECIAL = {'\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#',
               '_': r'\_', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}


# What a text of the title page may hold beside ASCII, each with the TeX command that prints it: a mark that a
# letter carries, with its accent command, and a letter that TeX has a command for. They are the commands that
# package.plain reads back into letters, without the ogonek: OT1, the font encoding of amsart when the preamble
# loads none, has no command for that accent.
ACCENT_COMMANDS = {mark: accent for accent, mark in TEX_MARKS.items() if accent != 'k'}
LETTER_COMMANDS = {letter: command for command, letter in TEX_LETTERS.items()}


def tex_letter(char):
    r"""The TeX command that prints a character outside ASCII, or None when the script has none for it.

    It has one for a letter of LETTER_COMMANDS, as `{\ss}`, and for a Latin letter that carries one mark of
    ACCENT_COMMANDS, as `\H{o}`. Under an accent that stands above the letter, i and j are written without their
    dot, as `\'{\i}`; the cedilla and the dot below stand under the letter, which keeps its dot."""
    if char in LETTER_COMMANDS:
        return '{\\' + LETTER_COMMANDS[char] + '}'
    letter, *marks = unicodedata.normalize('NFD', char)
    if len(marks) != 1 or marks[0] not in ACCENT_COMMANDS or not (letter.isascii() and letter.isalpha()):
        return None
    accent = ACCENT_COMMANDS[marks[0]]
    return '\\' + accent + '{' + ('\\' + letter if letter in 'ij' and accent not in 'cd' else letter) + '}'


def tex_plain(text):
    r"""A text that is no LaTeX, such as a name or an address of the title page, as LaTeX that prints it.

    A character that TeX reads as a command is written so that it is printed, and a letter outside ASCII as the
    TeX command that prints it (tex_letter), as in `Erd\H{o}s`: the method has the parts written so, in order
    that every TeX engine typesets them. An accent that the text gives as a character of its own is first joined
    to its letter. A character for which the script has no command stays as it is (unwritable)."""
    return ''.join(TEX_SPECIAL.get(char) or tex_letter(char) or char
                   for char in unicodedata.normalize('NFC', collapsed(text)))


def unwritable(authors):
    """The characters in the names, the addresses and the emails of these authors for which the script has no TeX
    command, each once and with its code point, as in "<character> (U+0105)", in the order of the code points.

    `tex_plain` leaves such a character as it is, in author lines that no repair session changes, and a TeX
    command that cannot typeset it stops the run with nothing that a session can correct. So whoever takes
    authors for a run refuses them for it before the run begins: `main` a title page file, and the finalize
    pipeline the authors of its configuration (finalize.Run.start). Authors that a run already has are not
    refused: the copy of the title page in its folder (Paper.__init__), and what the pipeline passes on to
    `produce` at each of its starts."""
    texts = (author[key] for author in authors for key in ('name', 'address', 'email') if key in author)
    found = {char for text in texts for char in unicodedata.normalize('NFC', collapsed(text))
             if ord(char) > 127 and tex_letter(char) is None}
    return [f'{char} (U+{ord(char):04X})' for char in sorted(found)]


# What a refusal says after it has named such characters.
UNWRITABLE = ('. The author details must be representable in ASCII TeX. The command converts supported Latin '
              'letters and accents automatically. Supply an approved spelling without the listed characters. '
              'For a name in another script, use a Latin transliteration.')


def read_title_page(path):
    """The authors that a title page file names: {"authors": [{"name", "address", "email"}]}; stops on another form."""
    try:
        page = json.loads(read_file(path))
    except (OSError, ValueError) as exc:
        raise Stop(f'the title page {path} cannot be read as JSON: {exc}')
    authors = page.get('authors') if isinstance(page, dict) else None
    if not isinstance(authors, list) or not all(
            isinstance(author, dict) and is_text(author.get('name'))
            and all(key not in author or is_text(author[key]) for key in ('address', 'email')) for author in authors):
        raise Stop(f'{path}: provide {{"authors": [...]}}. The array may be empty. Each author needs a nonempty '
                   '"name". If you include "address" or "email", give each as a nonempty string.')
    return [{key: author[key] for key in ('name', 'address', 'email') if key in author} for author in authors]


def read_classification(path):
    """The subject classification that a title page file gives under "msc2020": codes of the MSC 2020; stops on another form.

    The key is optional. The codes are not chosen by a session of this command: whoever runs it gives
    them, as the pipeline gives those that its selection chose for the registry."""
    try:
        page = json.loads(read_file(path))
    except (OSError, ValueError) as exc:
        raise Stop(f'the title page {path} cannot be read as JSON: {exc}')
    codes = page.get('msc2020', []) if isinstance(page, dict) else None
    if not isinstance(codes, list) or not all(isinstance(code, str) and MSC_CODE.fullmatch(code) for code in codes):
        raise Stop(f'the title page {path}: "msc2020", when it is given, is an array of codes of the Mathematics Subject '
                   'Classification 2020, such as 05A15')
    return list(codes)


def author_lines(authors):
    r"""The lines of the manuscript that name its authors, for amsart: \author, and \address and \email where given."""
    lines = []
    for author in authors:
        lines.append('\\author{' + tex_plain(author['name']) + '}')
        lines += ['\\' + key + '{' + tex_plain(author[key]) + '}' for key in ('address', 'email') if key in author]
    return lines


def assemble(plan, parts, authors=(), codes=()):
    """paper.tex from the parts, in the order of the plan, and the lines each part occupies in it.

    `authors` are the authors of the title page, each with a name and, where given, an address and
    an email. Without them the manuscript has no author line. `codes` are the codes of the subject
    classification, and the key words are those of the plan; amsart prints both at the foot of the
    first page, and a manuscript that is given neither has neither."""

    title = plan['title'].strip()
    # Without an author, amsart takes the title for the running head of the even pages and puts it in capitals
    # a second time, the letters of its formulas included. The head is set here instead, on every page and
    # also when the title page names authors, from the short title when the plan gives one.
    lines = (PREAMBLE + '\\newcommand{\\RunningHead}{' + plan.get('short_title', title).strip()
             + '}\n\\uppercasenonmath\\RunningHead\n\\begin{document}\n\\title{' + title
             + '}\n' + ''.join(line + '\n' for line in author_lines(authors))
             + ('\\subjclass[2020]{' + ', '.join(codes) + '}\n' if codes else '')
             + ('\\keywords{' + ', '.join(word.strip() for word in plan['keywords']) + '}\n' if plan.get('keywords') else '')
             + '\\begin{abstract}').split('\n')
    spans = []

    def add(name):
        body = part_lines(parts[name])
        spans.append((name, len(lines) + 1, len(lines) + len(body)))
        lines.extend(body)

    add('abstract')
    lines += ['\\end{abstract}', '\\maketitle', RUNNING_HEAD]
    for section in plan['sections']:
        heading = '\\section{' + section['title'].strip() + '}\\label{sec:' + section['id'] + '}'
        lines += ['', *heading.split('\n')]
        add(section['id'])
    if CITE.search(uncommented('\n'.join(lines))):
        lines += ['', '\\bibliographystyle{amsplain}', '\\bibliography{references}']
    lines += ['\\end{document}', '']
    return '\n'.join(lines), spans


TITLE_FIELD = re.compile(r'^\s*title\s*=\s*\{', re.M | re.I)


def capitals_kept(bibliography):
    """The bibliography for BibTeX, with the capitals of its titles kept where a TeX command writes them.

    A BibTeX style puts a title in lower case after its first letter and leaves alone what stands in
    braces. A group that begins with a command, as in {\\L}ukasiewicz or {\\'E}tale, is the exception:
    BibTeX reads it as one letter and lowers it with the rest, so that the name is printed with a small
    letter. A second pair of braces around such a group keeps the capital that the entry wrote."""
    out, position = [], 0
    for field in TITLE_FIELD.finditer(bibliography):
        index, depth = field.end(), 1  # just inside the braces of the field
        while index < len(bibliography) and depth:
            char = bibliography[index]
            if char == '{':
                depth += 1
                if depth == 2 and bibliography[index + 1:index + 2] == '\\':
                    end, inner = index + 1, 1
                    while end < len(bibliography) and inner:
                        inner += {'{': 1, '}': -1}.get(bibliography[end], 0)
                        end += 1
                    group = bibliography[index:end]
                    if not inner and re.search(r'[A-Z]', group):
                        out += [bibliography[position:index], '{', group, '}']
                        position = end
                    index, depth = end - 1, depth - 1 if not inner else depth
            elif char == '}':
                depth -= 1
            index += 1
    return ''.join(out) + bibliography[position:]


def found_statements(plan, parts):
    """The numbered statements in the parts, in the order of the paper, with the numbers TeX gives them."""
    found = []
    for number, section in enumerate(plan['sections'], 1):
        text = uncommented(parts.get(section['id'], ''))
        for count, match in enumerate(ENVIRONMENT.finditer(text), 1):
            label = LABEL.search(match[2])
            found.append({'label': label[1] if label else None, 'kind': match[1], 'section': section['id'],
                          'number': f'{number}.{count}', 'text': ' '.join(LABEL.sub('', match[2]).split()),
                          'proof_follows': bool(re.match(r'\s*\\begin\{proof\}', text[match.end():]))})
    return found


def cited_keys(text):
    r"""The keys of the bibliography that the \cite commands of a text name, in their order."""
    return [key.strip() for match in CITE.finditer(text) for key in match[1].split(',')]


def visible_names(text):
    """Keep the printed locator of a citation. Its keys identify bibliography entries."""
    return CITE.sub(lambda m: m[0][:m.start(1) - m.start()] + '}', text).replace('\\_', '_')


def identifier_pattern(names):
    """Matches a Lean name of the canon: a full dotted name, or a last component that no ordinary word resembles."""
    words = set()
    for name in names:
        short = name.rsplit('.', 1)[-1]
        if '.' in name:
            words.add(name)
        if len(short) >= 5 and ('_' in short or re.search(r'[a-z0-9][A-Z]|[A-Za-z][0-9]', short)):
            words.add(short)
    if not words:
        return re.compile(r'(?!)')
    return re.compile(r'(?<![A-Za-z0-9_.\\])(?:' + '|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True))
                      + r")(?![A-Za-z0-9_'])")


def machine_findings(materials, plan, parts):
    """What a machine can check in the manuscript: each finding with the part in which it is to be corrected.

    A finding is {"part", "problem"}. "problem" is a sentence for a repair session. "part" is the name
    of a part, or None when the finding concerns no single part: the title, which the plan holds."""
    found_problems = []

    def bad(part, problem):
        found_problems.append({'part': part if part in parts else None, 'problem': problem})

    elements = {e['name']: e for e in materials['elements']}
    texts = {'the title': plan['title'], 'abstract': parts['abstract'], **{s['id']: parts[s['id']] for s in plan['sections']}}
    uncommented_texts = {name: uncommented(text) for name, text in texts.items()}
    citations = {name: set(cited_keys(text)) for name, text in uncommented_texts.items()}
    # Every numbered statement is one the plan names, of the planned kind, in the planned section and order.
    found = found_statements(plan, parts)
    planned = [(item['label'], item['kind'], item['section']) for item in plan['statements']]
    got = [(item['label'], item['kind'], item['section']) for item in found]
    for label, kind, section in planned:
        if (label, kind, section) not in got:
            bad(section, f'part {section}: the plan requires a {kind} with \\label{{{label}}} here. No matching statement was found.')
    for item in found:
        if (item['label'], item['kind'], item['section']) not in planned:
            bad(item['section'], f"part {item['section']}: the {item['kind']} numbered {item['number']} "
                + (f"with \\label{{{item['label']}}}" if item['label'] else 'without a \\label')
                + ' is missing from the plan. Match each numbered statement to its planned element.')
    # A statement without a \label has the label None, which cannot be ordered beside a text; repr can.
    if sorted(got, key=repr) == sorted(planned, key=repr) and got != planned:
        for section in plan['sections']:
            here = [label for label, _, sid in planned if sid == section['id']]
            if here != [label for label, _, sid in got if sid == section['id']]:
                bad(section['id'], f"part {section['id']}: the numbered statements are not in the order of the plan: "
                    + ', '.join(here))
    by_label = {item['label']: item for item in found}
    for item in plan['statements']:
        # A statement is followed by its proof, or proved in the section the plan names, or cited and not proved.
        element, label, here = elements[item['element']], item['label'], by_label.get(item['label'])
        proof = proof_place(item, element)
        if here is None or proof is None:
            continue
        if proof == 'cited':
            if element['source'] not in cited_keys(here['text']):
                bad(item['section'], f"part {item['section']}: {label} lacks the required citation. "
                    f"Include \\cite{{{element['source']}}} in the statement, with the location if supplied.")
            if here['proof_follows']:
                bad(item['section'], f"part {item['section']}: {label} has a proof. Cite the source in its place.")
        elif proof == item['section']:
            if not here['proof_follows']:
                bad(proof, f"part {proof}: put the proof of {label} immediately after its statement in a proof environment.")
        elif not re.search(r'\\begin\{proof\}\[[^\]]*\\ref\{' + re.escape(label) + r'\}', uncommented_texts[proof]):
            bad(proof, f"part {proof}: the plan puts the proof of {label} here. Start it with "
                f"\\begin{{proof}}[Proof of ...~\\ref{{{label}}}]")
    layout = None
    for item in plan['others']:
        element = elements[item['element']]
        key = element['source']
        if item['treatment'] == 'cited' and key not in citations[item['section']]:
            bad(item['section'], f"part {item['section']}: cite the source of {item['element']} in the running text. "
                f"The required citation with key '{key}' is missing.")
        if item['treatment'] == 'absorbed' and element['kind'] == 'statement' and key:
            layout = layout or Layout(materials, plan)
            for sid in layout.homes(item['element']):
                if key not in citations[sid]:
                    bad(sid, f"part {sid}: cite the source of {item['element']} at the point of use. "
                        f"The required citation with key '{key}' is missing.")
    # A formula that several sections use is displayed by the section the plan names, under the plan's label.
    for entry in plan.get('displays') or []:
        if '\\label{' + entry['label'] + '}' not in uncommented_texts[entry['section']]:
            one = len(entry['used_in']) == 1
            bad(entry['section'], f"part {entry['section']}: missing \\label{{{entry['label']}}}. "
                + ('Section ' if one else 'Sections ') + ', '.join(entry['used_in']) + (' needs' if one else ' need')
                + " this shared formula: " + shortened(entry['formula'], 200))
    # Labels and citations resolve. A label the plan gives to a section is that section's: when it is defined twice
    # the other part gives it up, and when it is missing the part that owes it is the one to correct.
    owner = {**{item['label']: item['section'] for item in plan['statements']},
             **{entry['label']: entry['section'] for entry in plan.get('displays') or []}}
    defined = [(name, m[1]) for name, text in uncommented_texts.items() for m in LABEL.finditer(text)]
    labels = Counter('sec:' + section['id'] for section in plan['sections'])
    labels.update(label for _, label in defined)
    for label in sorted(label for label, count in labels.items() if count > 1):
        places = [name for name, other in defined if other == label]
        keeper = owner.get(label, None if label.startswith('sec:') else places[0])
        for name in dict.fromkeys(places):
            if name != keeper or places.count(name) > 1:
                bad(name, f'{name}: \\label{{{label}}} is defined more than once'
                    + (f', here and in {keeper}; use a different label in this part' if name != keeper and keeper else ''))
    keys = set(materials['bibliography_keys'])
    for name, text in texts.items():
        plain = uncommented_texts[name]
        for target in sorted({m[1] for m in REF.finditer(plain) if m[1] not in labels}):
            bad(owner.get(target, name), f'{name}: \\ref{{{target}}} points to a label that the manuscript does not define')
        for key in sorted(citations[name] - keys):
            bad(name, f"{name}: '{key}' in \\cite{{{key}}} is missing from references.bib. Cite only works listed there.")
        commands = sorted({m[1] for m in FORBIDDEN.finditer(plain)})
        if commands and name != 'the title':
            bad(name, f'{name}: remove the following commands from this part: ' + ', '.join('\\' + c for c in commands) + '. The command supplies the '
                'preamble, title, section headings and bibliography.')
        strange = sorted({c for c in text if ord(c) > 127})
        if strange:
            bad(name, f'{name}: the manuscript must be written in ASCII. Use LaTeX commands for these characters: ' + ' '.join(strange))
    abstract = uncommented_texts['abstract']
    if REF.search(abstract) or CITE.search(abstract):
        bad('abstract', 'abstract: remove all references and citations so the abstract stands by itself, without \\ref and without \\cite')
    if ENVIRONMENT.search(abstract) or PROOF_ENVIRONMENT.search(abstract):
        bad('abstract', 'abstract: state the main result in prose. Keep numbered statements and proofs '
            'in the sections assigned by the plan.')
    # The paper names no declaration or module of the canon and does not mention Lean, anywhere in a part, comments
    # and labels included. Only the words are looked for; another way of speaking of a formal proof is not.
    pattern = identifier_pattern(materials['identifiers'])
    where = ' (method, section "Presenting the mathematics without the software")'
    for name, text in texts.items():
        plain = visible_names(text)
        names = sorted({m[0] for m in pattern.finditer(plain)})
        if names:
            bad(name, f'{name}: replace these Lean identifiers with mathematical names: '
                + ', '.join(names) + where)
        words = sorted({m[0] for m in LEAN_WORDS.finditer(plain)})
        if words:
            bad(name, f'{name}: remove the reference to the proof software. This passage contains the '
                + ('word ' if len(words) == 1 else 'words ') + ', '.join(words) + where)
    return found_problems


# ----------------------------------------------------------------------------- typesetting

def tex_recipe(command):
    """The command lines that typeset paper.tex in its folder, or None when no TeX command is available."""
    if not command:
        command = next(([path] for path in map(shutil.which, ENGINES) if path), None)
        if command is None:
            return None
    elif shutil.which(command[0]) is None:
        raise Stop(f'the TeX command {command[0]} was not found')
    engine = Path(command[0]).stem.lower() if len(command) == 1 else None
    if engine == 'tectonic':
        return [[command[0], '--keep-logs', 'paper.tex']]
    if engine == 'latexmk':
        return [[command[0], '-pdf', '-interaction=nonstopmode', '-halt-on-error', '-file-line-error', 'paper.tex']]
    if engine == 'pdflatex':
        run = [command[0], '-interaction=nonstopmode', '-halt-on-error', '-file-line-error', 'paper.tex']
        path = Path(command[0])
        bibtex = str(path.with_name('bibtex' + path.suffix)) if path.parent != Path('.') else 'bibtex'
        return [run, [bibtex, 'paper'], run, run]
    return [[*command, 'paper.tex']]


def remove_pdf(folder):
    """Take paper.pdf out of a folder, so that a PDF there is always one of the manuscript beside it.

    Windows does not remove a file that another program has open, and a viewer keeps a PDF open while it shows
    it. The command cannot free the file, so it stops and says what does."""
    path = Path(folder) / 'paper.pdf'
    try:
        path.unlink(missing_ok=True)
    except PermissionError as exc:
        raise Stop(f'{path} cannot be removed ({exc}). On Windows a PDF viewer or another program '
                   'may have the file open. Close the file there and give the command again. '
                   'Use --resume for an interrupted run or --typeset-only for a finished manuscript.')


def typeset(folder, recipe):
    """Run the TeX commands in the folder; returns the errors of the run, or nothing when paper.pdf was made.

    A command that does not finish within TEX_SECONDS stops the run, as one that cannot be started does, and so
    does one that does not find a file of the TeX installation (MISSING_FILE): it reports no error that a change
    of a part would answer, so it is not handed to a repair session."""
    folder = Path(folder)
    remove_pdf(folder)
    # What an earlier typesetting left beside the manuscript goes as well, so that this one starts from paper.tex
    # alone. A TeX command that was ended in the middle of a run, at its time limit, with the script or with the
    # machine, can leave paper.aux or paper.bbl cut off inside a line, and the next run stops at such a file with
    # an error that no part of the manuscript causes.
    for path in folder.glob('paper.*'):
        if path.name != 'paper.tex' and path.is_file():
            try:
                path.unlink()
            except OSError:
                pass  # a file that another program holds stays, and TeX meets it as it would have before
    cites = bool(CITE.search(uncommented(read_file(folder / 'paper.tex'))))
    for command in recipe:
        bibtex = Path(command[0]).stem.lower() == 'bibtex'
        if bibtex and not cites:
            continue  # BibTeX fails on a paper that cites nothing
        # What the command prints goes into a file and not into a pipe. When the time is up, subprocess.run can end
        # the command alone, and on Windows it then reads a pipe to its end, which comes when the last program that
        # holds the pipe has ended: a program the command started, as latexmk starts pdflatex, would keep the run
        # where it is for as long as that program goes on.
        with tempfile.TemporaryFile() as printed:
            try:
                done = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=printed,
                                      stderr=subprocess.STDOUT, timeout=TEX_SECONDS, **popen_options())
            except subprocess.TimeoutExpired:
                raise Stop(f'{command[0]} did not finish within {TEX_SECONDS} seconds. A timeout identifies no '
                           'passage to repair. Check for delays such as downloads on the first run. '
                           'Use --resume for an interrupted run or --typeset-only for a finished manuscript.')
            except OSError as exc:
                raise Stop(f'{command[0]} could not be started: {exc}')
            printed.seek(0)
            output = printed.read().decode('utf-8', errors='replace').replace('\r\n', '\n')
        with (folder / 'typeset.log').open('a', encoding='utf-8', newline='\n') as stream:
            stream.write('$ ' + ' '.join(command) + '\n' + output + '\n')
        if done.returncode and not (bibtex and done.returncode == 1):  # BibTeX returns 1 for warnings
            log = folder / 'paper.log'
            text = (log.read_text(encoding='utf-8', errors='replace') if log.is_file() else '') + '\n' + output
            lacking = MISSING_FILE.search(text)
            if lacking:
                raise Stop(f'{command[0]} could not find a required TeX file: {lacking[0]}. '
                           'The paper command supplies the preamble and bibliography style. '
                           'Section editors cannot repair a missing installation file. Make the file available '
                           'or specify another TeX command. Use --resume for an interrupted run or '
                           '--typeset-only for a finished manuscript.')
            lines = text.splitlines()
            starts = [i for i, line in enumerate(lines) if line.startswith('!') or re.match(r'\S*:\d+: ', line)
                      or 'error:' in line.lower()][:10]
            errors = ['\n'.join(lines[i:i + 5]) for i in starts] or ['\n'.join(lines[-30:])]
            return [f"{' '.join(command)} ended with exit code {done.returncode}", *errors]
    if not (folder / 'paper.pdf').is_file():
        return ['the TeX command ended without an error and left no paper.pdf']
    # Only the final engine pass can tell whether references have resolved.
    # A wrapper can report warnings from earlier passes in its console output.
    log = folder / 'paper.log'
    final = log.read_text(encoding='utf-8', errors='replace') if log.is_file() else output
    unresolved = re.findall(r'LaTeX Warning: (?:Citation|Reference) [^\n]*?undefined[^\n]*', final)
    if unresolved or re.search(r'LaTeX Warning: There were undefined (?:references|citations)', final):
        return ['Unresolved citations or references after the final TeX pass. Check labels and bibliography keys.',
                *dict.fromkeys(unresolved)]
    return []


# Where TeX opens the bibliography. Its log names the file as `(paper.bbl` or `(./paper.bbl`, and it breaks a line
# after 79 characters, also inside a name, so a line end may stand anywhere in this one.
BIBLIOGRAPHY_OPENED = re.compile(r'\((?:\.\n?/\n?)?' + r'\n?'.join(re.escape(char) for char in 'paper.bbl'))


def wide_lines(log):
    """The lines that TeX set wider than the text block by more than WIDE_PT, as its log reports them.

    TeX reports such a line as a warning and typesets the paper all the same, with the line standing
    out into the margin. It gives the line by its number in the file it is reading. That file is
    paper.tex up to the bibliography, which is the last thing in the manuscript and which TeX reads
    from paper.bbl. A number that the log gives from there on is therefore no line of paper.tex, and
    such a line is reported without one: it stands in the bibliography, or in the addresses that the
    class prints below it."""
    log = Path(log)
    if not log.is_file():
        return []
    text = log.read_text(encoding='utf-8', errors='replace')
    opened = BIBLIOGRAPHY_OPENED.search(text)
    body, rest = (text[:opened.start()], text[opened.start():]) if opened else (text, '')
    found = []
    for width, single, first, last in OVERFULL.findall(body):
        if float(width) > WIDE_PT:
            where = f'line {single}' if single else f'lines {first} to {last}'
            found.append(f'paper.tex, {where}: TeX set a line {float(width):.0f}pt wider than the text block')
    found += [f'the bibliography, or the addresses below it: TeX set a line {float(width):.0f}pt wider than the text block'
              for width, _, _, _ in OVERFULL.findall(rest) if float(width) > WIDE_PT]
    return list(dict.fromkeys(found))


# A displayed formula that is too long for its line does not always stand out into the margin. TeX first closes
# up the spaces around its + and - signs, and when the formula has a number it moves the number to a line of its
# own; neither is an "Overfull" line of the log. So the manuscript is typeset a second time, only to be measured:
# with these lines in its preamble a display cannot close up its spaces, and a numbered `equation` has the width
# of its line less the room of its number, which is then left out. What TeX then reports as too wide is a display
# that has less room than it needs. The PDF of this typesetting is not used.
DISPLAY_ROOM = (r'\makeatletter\everydisplay\expandafter{\the\everydisplay\medmuskip=4mu plus 2mu\relax}'
                r'\let\paper@equation\equation\def\equation{\paper@equation'
                r'\setbox\z@\hbox{\maketag@@@{(\theequation)}}'
                r'\advance\displaywidth-\dimexpr\wd\z@+\fontdimen6\textfont2\relax\def\maketag@@@##1{}}\makeatother')
TIGHT = re.compile(r'Overfull \\hbox \(([0-9.]+)pt too wide\) detected at line (\d+)')


def tight_displays(folder, recipe):
    """The displayed formulas of the typeset manuscript in `folder` that have less room than they need.

    Each is given by the line of paper.tex at which it ends. A display that `wide_lines` reports from the log of the
    manuscript itself, as wider than the text block by more than WIDE_PT, is left to it. One that this log reports as
    wider by less is measured here like the others: it stands out a little with its spaces closed up. When the second
    typesetting fails or does not finish, nothing is reported: the manuscript itself was typeset, and this measurement
    adds to that and decides nothing about it."""
    folder = Path(folder)
    measured = folder / 'displays'
    measured.mkdir(exist_ok=True)
    write_text(measured / 'paper.tex',
               read_file(folder / 'paper.tex').replace('\\begin{document}', DISPLAY_ROOM + '\\begin{document}', 1))
    if (folder / 'references.bib').is_file():
        shutil.copyfile(folder / 'references.bib', measured / 'references.bib')
    try:
        if typeset(measured, recipe):
            return []
    except Stop:  # the TeX command did not finish in its time
        return []
    logs = [path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''
            for path in (folder / 'paper.log', measured / 'paper.log')]
    known = {line for width, line in TIGHT.findall(logs[0]) if float(width) > WIDE_PT}
    found = {}
    for width, line in TIGHT.findall(logs[1]):
        if float(width) > WIDE_PT and line not in known:
            found[line] = max(found.get(line, 0.0), float(width))
    return [f'paper.tex, line {line}: the displayed formula that ends here is {width:.0f}pt wider than the room it has '
            'on its line (beside its number, when it has one), so TeX closed up the spaces in it or moved its number to '
            'a line of its own' for line, width in sorted(found.items(), key=lambda item: int(item[0]))]


WIDE_LINE = re.compile(r'paper\.tex, lines? (\d+)')


def part_at(spans, line):
    """The part whose text holds a line of paper.tex, or None for a line that the script supplied."""
    return next((name for name, first, last in spans if first <= line <= last), None)


# ----------------------------------------------------------------------------- prompts

CONTEXT = '''The article presents a proof or refutation of the original proposition, called the root. \
The researchers’ shared Lean library and written records form the canon. A public Lean declaration and its record \
together form an element. Use only the files supplied for this assignment. You cannot consult other sessions.'''

METHOD_BEFORE_CHECKS = '''- Read `paper-method.md` in full first. It gives the conventions for this article.'''

# The prompt of the planning session is made of the pieces below. The session that repairs the plan of a draft and
# the session that resolves what the readings left open are given the keys of a plan and the conditions under which
# the script accepts one in the same words.
PLAN_OPENING = '''Plan the argument of a mathematical article and decide what each section will establish. \
Writers work in separate sessions. The command combines your plan with the research records to brief each writer.

{next_step}

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
- Read `materials-digest.md` in full. It includes the problem, dependencies, statements and bibliography. Open the \
files it names in `elements/` whenever a decision depends on an explanation, proof or source. Work out which \
results carry the argument and where the reader will need the most help. Read the proof before deciding that a writer can \
explain a step in a few words. Revisit the records when planning reveals a dependence \
between sections or a convention that another writer will need.
- Use `exemplars.md` to choose ''' + str(CHOSEN_PAPERS) + ''' articles suited to this subject and length. You may \
inspect `exemplars/<key>.tex` before choosing. Read the selected articles in full before planning. Follow the \
section "Learning from published papers" in the method. Writers receive your study and two articles per section.

Write two files. In `output/study.md`, explain what the writers can learn from the selected articles. \
In `output/plan.json`, give the plan as one JSON object. The writers need to know which statements \
they can use, what those statements mean and where each proof belongs.

On a retry, you may correct the earlier selection or choose the papers afresh. \
Make sure the section assignments and `output/study.md` match the six papers you finally choose.

'''
PLAN_KEYS = '''## The plan in `plan.json`

Use LaTeX for printed text. Double each backslash in a JSON string. Use arrays for "exemplars", "keywords", \
"sections", "statements", "others", "notation" and "displays". Use [] for an empty list.

### The article as a whole

- "exemplars" gives the ''' + str(CHOSEN_PAPERS) + ''' distinct keys chosen for this article.
- "title" gives the full title. For a title longer than about 55 letters and spaces, also give a "short_title" \
for the running head. The command omits the running head if it would crowd the page number. Write all titles, including \
section titles, and all "keywords" in ASCII, with TeX commands for accents. Make sure each title stands \
on its own. Leave references to numbered statements and formulas out of the paper title and running head.
- "keywords" gives a few terms or phrases a reader would search for. The command prints them on the first page.
- "outline" explains the strategy, the main difficulty and how the proof overcomes it. Show how each section \
contributes to the argument.

### Sections

List the "sections" in order, starting with the introduction. The abstract and references go outside this list. \
For each new section choose an "id" matching `[a-z][a-z0-9-]*` other than "abstract" or "cited". \
The id becomes a file name. On Windows avoid device names such as "aux", "con" and "nul". \
Include the "id" and "title" in each entry. Use \
"content" to describe the section in a sentence or two. In "exemplars", list ''' + str(SECTION_PAPERS) + ''' different keys from \
the chosen set. Select articles with useful examples of this kind of section.

### Where each element appears

Place each element exactly once, in "statements" or "others". Use the exact name from the materials for "element".

List the numbered statements in "statements" in manuscript order. Give each its "element", "section" (the \
section id), "kind" (theorem, proposition, lemma, corollary or definition) and a unique "label" matching \
`[a-z]+:[a-z0-9-]+`. Use mathematical labels such as "thm:main". Reserve sec:, eq: and subsec: for sections, \
equations and subsections. Add a "reason" for numbering a step.

For each numbered result, decide whether to prove it immediately, defer its proof or cite a source.

- Omit "proof" for definitions and for proofs that follow the statement immediately.
- For a deferred proof, give the later section id in "proof".
- If the record designates a direct source, set "proof" to "cited". An application of a more general theorem \
still needs a proof.

In "others", give each unnumbered element its "element" name and "treatment". Add a "reason" for every \
unnumbered unit. For a replacement, explain in "reason" why the other element can take its place.

- For "absorbed", give a nonempty "into" array. For a step in a proof or a definition needed in a statement, \
give the full Lean name of the numbered element that uses it. List all such elements. For use in running text, \
give section ids.
- For "cited", give "section", the id of the section that cites the result in running text.
- For "not_stated", give "by", the name of the element that replaces it. That element must appear in the paper.

### Shared notation and references

In "notation", use "symbol" for the symbol or name of each shared object. Give its exact "meaning", including any \
conventions. In "elements", list the names of the definitions for that object. Give [] if there are none. \
List each definition in only one entry.

Several sections can refer to the same formula in a numbered statement. For a shared display, give one \
entry in "displays".

- In "section", give the id of the first section that needs the formula. Start the unique "label" with `eq:<id>-` \
using that id. Complete it with lowercase letters, digits and hyphens.
- Give the supporting declaration in "element" and the LaTeX expression in "formula", using the agreed notation.
- In "used_in", list the ids of the later sections that refer to the display. This array must be nonempty.
'''
# One more key, which only the plan of a draft is asked for (--draft): requests to look for sources.
PLAN_CITATIONS = '''
### Requests for sources in a draft

Use the "citations" array to request searches for sources. Give [] if there are none. Request a search for a theorem \
when you recognise the exact result as one the paper should cite but the record designates no direct source. \
A resemblance to a familiar theorem is insufficient. Give at most one request per theorem.

For each request, give the exact element name in "element". In "result", describe the claim using the \
mathematical terms and formulation you found in the canon. Include the name used in the literature and the \
author when you know them. In "reason", explain why the paper needs a source for this result.

A separate session investigates these requests when preparing a publication package. Until the record \
identifies a direct source, plan to prove or absorb the result.
'''
PLAN_ACCEPTS = '''
## Check the plan before returning it

- Account for every element once. References to it elsewhere in the plan are allowed. Check kinds, labels, sections and reasons against the formats above.
- The main result is a theorem stated in the first section before every other theorem, proposition, lemma and corollary.
- Definitions precede the statements that need them. If a proof relies on a later numbered statement, assign \
the proof to a later section where that result will be available. A local proof must immediately follow its statement.
- To absorb an element into a numbered statement, check where the statement or its proof uses it.{absorbed}
- Only an element whose record names a source can use a citation in place of a proof.
- If you omit a duplicate proof, identify the declaration you retain.
- To replace a definition, check that the two definitions agree. A theorem mentioning both can show this. \
If you omit a statement of agreement, name the definition you use in its place.
- "exemplars" names ''' + str(CHOSEN_PAPERS) + ''' different keys from the collection, and every section names \
''' + str(SECTION_PAPERS) + ''' different keys from that set.
- Check that one element supports each shared display. List only later sections in "used_in".
- Check shared notation beyond the definitions the command can detect, including quantities introduced in proofs.'''
# The session resolving findings in the assembled paper has neither the digest nor a section brief (whole_kit).
PLAN_WRITERS = {
    'absorbed': ' The digest lists the dependencies the materials trace. Where they do not connect the statement to the '
                'element, the brief tells the writer so.'}
PLAN_CLOSING = '''

Leave the writing of the article to the section writers.
'''


def plan_accepts(writers=True):
    """The checks of PLAN_ACCEPTS, with what the briefs tell the section writers where `writers` follow the plan."""
    return PLAN_ACCEPTS.format(**(PLAN_WRITERS if writers else dict.fromkeys(PLAN_WRITERS, '')))


def plan_revision_instructions(plan, materials, writers=True):
    """Instructions for a session revising the supplied plan; without `writers`, for one that no section writer
    follows (plan_accepts)."""
    instructions = PLAN_KEYS + plan_accepts(writers)
    if any(section.get('id') == 'cited' for section in plan['sections']):
        instructions += ('\n- If you keep the existing section id "cited", assign proofs to other sections. '
                         'For a numbered result stated there, omitting "proof" has the same effect as '
                         'setting it to "cited".')
    return instructions + main_note(materials)


BRIEF_FILE = '''- Read `brief.md` in full. It gives the outline, shared notation, statements, labels, assignments \
and records for this section. Use the current plan for assignments, notation and references.'''

RESEARCH_FILES = '''- `root.md` gives the problem in words and Lean, the settling declaration and the account of the \
problem, if one exists. {root}
- `elements.md` lists the full records under `elements/`. {elements}
- Cite only works in `references.bib`, using their keys.'''
ROOT_FIRST = 'Read the whole file for the introduction.'
ROOT_LATER = ('Read the original question in words to check the conventions it uses. Consult the rest of the file '
              'if the outline leaves a question about the argument.')
ELEMENTS_SECTION = ('Use `plan.json` for details outside your brief. Open a full record when a summary leaves a question '
                    'about a definition or proof unanswered.')
ELEMENTS_WHOLE = ('Read the records behind passages you change. '
                  'Where the manuscript proves a result by specialising a cited theorem, preserve that form of proof.')

STUDY_FILE = '''- `study.md` describes how the six chosen articles present their mathematics.'''

WRITE_PROMPT = '''Write "{title}" (section `{id}`){also}. {order}

**Plan for the finished section**

> {content}

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
''' + BRIEF_FILE + '''{drafted}
''' + RESEARCH_FILES + '''
{parts}
''' + STUDY_FILE + '''
- The two model articles for this section are {papers}. Read the study and both articles in full before writing. Look at \
how they present arguments like yours. Draw the mathematics from the supplied records.

## Writing your section

Keep the plan's order, statement kinds, labels and notation. Refer to another section as `Section~\\ref{{sec:<id>}}` \
and to its numbered statements by kind and label. For shared displays follow the labels and instructions in the \
brief. Other sections may change, so do not refer to their local equations, subsections or remarks. Start your own \
equation and subsection labels with `eq:{id}-` and `subsec:{id}-`.

Before writing a proof, work through its argument from the full records, including the steps absorbed into it. \
Check that earlier results apply under this section’s hypotheses. When a statement is already written, make \
sure the proof establishes it as written. When only the plan is available, use the declaration and agreed notation \
to determine the exact claim. A summary can omit a condition that matters here.

Define local notation when you introduce it. For an object already defined, use the agreed notation and refer \
back to the definition if needed. If you need an unnumbered step from another argument, give it where you use it. \
Keep a derivation within the proof that needs it. Check mathematical claims outside proofs against the elements, \
including a display used outside its proof.

Write `output/{id}.tex`, beginning after the section heading.{abstract} Follow the method's section "Writing a section or abstract in LaTeX". \
Read your section from the beginning as the intended reader would. Correct any step the reader could not follow.
'''
# What the writer of a section is told when the paper is written from a draft (--from-draft).
DRAFTED = (' Check the draft texts in the brief against the elements before using them. Follow the instructions '
           'under "Draft statements and formulas".')
ORDER_FIRST = 'Write the introduction first. The other writers will receive it and the abstract.'
ORDER_AGAIN = 'The completed sections in `parts/` were written before the interruption.'
ORDER_LATER = 'Use the introduction and abstract to see how the paper presents the result. Other writers may still be working in parallel.'
NO_PARTS = '- No section was finished when this session started, so this folder has no `parts/`.'
PARTS = ('- Match the terminology and style of the completed sections in `parts/`. The following files were available '
         'when this session began: {held}.{others}')
PARTS_OTHERS = ' Rely on the plan for sections that are still in progress.'

RESPONSE = '''

Also write `output/response.json`. Give an array with one object for each assigned finding in order, or \
an empty array when there is no finding. Number the findings from 1 within this assignment.

`{"finding": <number>, "action": "revised" or "kept", "note": "<what you changed and where, or why the text stays>"}`'''

# What a repair session is told about its findings: for a session that repairs one section, and for the session that
# takes up what concerns no single section and may change every part. Each text says first what the findings are and
# then what the session does with them; a narrow repair is told the first in the same words and the second otherwise.
READ_SECTION = '''A reader assessed the manuscript without access to the research. In `findings.json`, "findings" lists the \
problems assigned to this section. "understanding" gives the reader's account of the result and proof{compared}.'''
READ_DECIDE = '''Check each finding against the current manuscript. If an earlier edit already solved the problem, \
the reader misread a clear passage or the request conflicts with the method, keep the text and explain why.'''
READ_ELSEWHERE = ''' If the correction belongs entirely in another section, keep the text here. Identify that section \
in your note and say what needs to change there.'''
READ_WHOLE = '''In `findings.json`, "understanding" gives a reader's account of the result and proof from the \
manuscript alone. The report predates this round of repairs. The "findings" array lists problems that span \
sections or concern the paper as a whole. Check what still needs attention in `paper.tex`.'''
COMPARED_SECTION = '''For each label in `findings.json`, check the reported difference against the element. \
If the text already agrees, explain why, including any change of convention. Otherwise restore exact agreement, \
then adjust the proof and any uses in this section as necessary. Check uses and deferred proofs elsewhere in \
`paper.tex`. If you find a problem outside your section, describe the correction in your note. The command \
records the note in the repair log but does not assign the work to another editor.'''
LIKE_FOUND = '''A reader compared the manuscript with ''' + str(LIKENESS_PAPERS) + ''' other articles. In \
`findings.json` each reported departure{scope} gives the location, manuscript quotation (empty for an omission), \
examples from the articles and the difference the reader noticed.'''
LIKE_SECTION, LIKE_WHOLE = (LIKE_FOUND.format(scope=scope)
                            for scope in (' in this section', ' affecting the whole paper'))
LIKE_KEPT = '''Preserve the mathematics, plan and conventions in the method. The reader compared the \
manuscript with articles outside the six chosen for writing. Use the quoted passages to judge the range of \
published practice without copying or paraphrasing them. If the text already fits that range, keep it and \
explain why. Do the same if the concern no longer applies or a change would violate the method or plan.'''
COVERED_FINDINGS = '''Check each passage in `findings.json` against the current manuscript. Use the location \
("where") and exact text ("quote") to find the claim ("asserts"). Read the reported problem ("difference") \
in context. Answer each finding separately even when several quote the same words.'''
COVERED_ABSTRACT = '''For the abstract’s account of the main result, check the main theorem itself. Narrow any \
overstatement to what that theorem establishes.'''
COVERED_DECIDE = '''For each mathematical finding, "nearest" names the closest element the reader found. Check \
whether one element covers the whole claim, starting with the one named here. For a claim about a specific \
result, check that result itself. If you find the support the method requires, \
keep the passage and identify the element in your note.

For an unsupported claim, check where the argument needs it. If a proof relies on the claim, verify that \
the derivation works under the hypotheses of that proof. Do not add a proof to justify a new claim in the running text.

If a derivation belongs in just one proof in this section, move it unchanged to the point of use inside that \
proof. Report "moved" only for this case. Keep the quoted words, formulas and labels together inside the \
proof and remove them from the running text. Keep labelled formulas before their references. The check \
normalises whitespace. Adjust the surrounding text only as needed.

For other unsupported claims in the running text, cut the claim or limit it to what one element supports. \
Preserve the steps the reader needs and adjust dependent passages within your assignment.

A formula already inside a proof can stay as a step. If its use outside the proof is unsupported, remove or \
correct that use within your assigned parts and report "revised". A move cannot fix a result still relied on \
outside that proof. If the correction requires edits outside your assignment or would break a proof, keep the passage and \
explain what remains to be done.'''
COVERED_ATTRIBUTION = '''For a finding with "source", use the bibliography key in that field to find the evidence \
for the work in `attributions.json`. Check what the manuscript says the work contains against a quotation from the stated location, \
or from anywhere in that work if no location is given. For a claim about what the work omits, require the same observation in a supplied record sentence for that work.

Keep a supported attribution and identify the evidence. Otherwise narrow it to what the evidence shows or \
remove it, dropping the citation if nothing else requires it. Preserve supported mathematics and leave the \
bibliography alone. Moving a passage cannot correct an unsupported attribution. Report "revised" if you \
corrected or removed the attribution and "kept" if you left it unchanged.'''
RESPONSE_MOVED = RESPONSE.replace('"revised" or "kept"', '"revised", "moved" or "kept"')
# What a session that repairs the LaTeX is told of this file. It returns its changed parts and nothing else, and
# writes the file only when it changes no part, to say why (Paper.repair_session).
RESPONSE_UNCHANGED = '''

If you leave every part unchanged, write `output/response.json` to say why. Give an array with one object for \
each assigned finding in order. Number the findings from 1 within this assignment.

`{"finding": <number>, "action": "kept", "note": "<why the text stays>"}`'''

SECTION_KINDS = {
    'machine': '''Check each problem in `findings.json` against the plan and the manuscript. Correct the problems \
you can resolve within your assigned parts. If a reference points to a missing label, check what it should \
refer to. Restore a label only on the intended statement or formula.''',
    'wide': '''TeX produced a PDF. An overfull line can stand out into the margin. A display can also be too \
wide even when no text protrudes, if TeX closes up the spaces inside the formula or moves its number to a \
separate line. Use the line numbers and measurements in `findings.json` to locate each problem in `paper.tex`.

Break long displays across lines and preserve each number and label. For an overfull paragraph, give TeX a \
place to break the line by displaying a formula or rewording the sentence. Follow the method’s typesetting \
conventions and preserve the mathematical meaning.''',
    'reading': READ_SECTION.format(compared='. Another session compares that understanding with the research') + '''

''' + READ_DECIDE + READ_ELSEWHERE + ''' Otherwise revise the passage so readers can follow the argument. You may need to reconstruct it from the \
records in your brief.''',
    'comparison': COMPARED_SECTION,
    'likeness': LIKE_SECTION + '''

Revise the section to address these departures in structure, wording or flow. ''' + LIKE_KEPT}

WHOLE_KINDS = {
    'machine': '''Check each problem in `findings.json` against the plan and the manuscript. Correct any errors in \
the manuscript parts. A broken reference in the title may point to a label missing from a \
section. Restore a missing label only if the plan assigns it to the intended statement or shared formula. \
If the title itself is wrong, this repair cannot change it.''',
    'typeset': '''TeX could not typeset the manuscript. Use the errors in `findings.json` to find the affected \
lines of `paper.tex`. Trace each error to its cause, which can lie in an earlier part. Correct errors in \
the parts you can edit. The command supplies the title and bibliography separately.''',
    'reading': READ_WHOLE + '''

Compare the reader's understanding with `root.md`, the outline and the records of the main theorem and its \
direct dependencies. Repair any remaining failure to convey the result or argument, even if no individual finding \
mentions it. If the text already makes the point clear, a reader's mistake alone need not prompt a rewrite.

If "section_notes" is present, each entry gives a finding and the section editor’s reason for leaving the \
text unchanged. Check whether the cause lies elsewhere in the manuscript. Use the notes to guide this check \
and judge the current text for yourself. Respond only to the entries in "findings". If that list is \
empty, still check the reader’s understanding and return [] in `output/response.json`.

If a section edit already resolved a finding, point to the correction and report "kept". Also keep the text \
if the reader misread a clear passage or asked for something the method excludes. If a fix requires a \
change to the plan, such as a new title, report "kept" and explain the constraint. Otherwise correct the problem.''',
    'likeness': LIKE_WHOLE + '''

Address the departures across the affected parts. If the only remedy would change the plan, for example by \
changing the title, keep the text and explain the constraint. ''' + LIKE_KEPT}

# What a narrow repair is told in the place of the second half, the same for a section and for the whole. It is the
# last repair that its findings receive: no reading of the whole manuscript is made for what it leaves, only a reading
# of the passages it changed, so it changes the passages that its findings name and nothing else.
NARROW = '''Keep this repair narrow. Change only the passages named in the findings and what is necessary to \
make those changes work, such as introducing a term before its first use. If a general complaint gives examples, \
limit any corrections to those passages and note that the rest remain unchanged. If the only solution requires a broader rewrite or a \
change to the plan, keep the text and say what would be needed.

Identify every passage you changed for each finding in your note. The command requests a reading of the changes in \
context to judge separately whether each change is sound and whether the edits answer the finding. If the reader finds an edit unsound, \
the command can undo all edits linked to it through the findings. Leave unrelated passages untouched.'''
NARROW_AGAIN = '''

Where "open_because" appears, it explains why the finding remains open. Judge the current text afresh. A prior \
edit may have been kept, reversed or found insufficient. Some findings have had no repair yet.'''
NARROW_READ = ''' Otherwise revise the passage named in the finding so the next reader can follow it.'''
NARROW_LIKE = '''For a departure that still applies, change the passage that the finding quotes or supply the \
missing material where the reader needed it. Choose wording suited to this argument. '''
NARROW_TITLE = ''' For a finding about the title, keep it unchanged and explain that the plan fixes it.'''
NARROW_SECTION_KINDS = {
    'reading': READ_SECTION.format(compared='') + '\n\n' + READ_DECIDE + READ_ELSEWHERE + NARROW_READ + '\n\n' + NARROW,
    'comparison': COMPARED_SECTION + '\n\n' + NARROW,  # like 'coverage': its findings come from no reading of the whole manuscript
    'likeness': LIKE_SECTION + '\n\n' + NARROW_LIKE + LIKE_KEPT + '\n\n' + NARROW,
    'coverage': COVERED_FINDINGS + '\n\n{guidance}\n\n' + NARROW}
NARROW_WHOLE_KINDS = {
    'reading': READ_WHOLE + '\n\n' + READ_DECIDE + NARROW_READ + NARROW_TITLE + '\n\n' + NARROW,
    'likeness': LIKE_WHOLE + '\n\n' + NARROW_LIKE + LIKE_KEPT + NARROW_TITLE + '\n\n' + NARROW}

SECTION_REPAIR_PROMPT = '''Repair only "{title}" (section `{id}`).{also} Other sections may be under repair at \
the same time. Keep the plan fixed. Use the current manuscript to check what readers already know and how \
later passages depend on your section.

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
- `paper.tex` shows the assembled manuscript. {spans}
- Limit your edits to the contents of {held}.
- `findings.json` gives the problems assigned to you.

{kind}

## Use the plan and records to make the repair

''' + BRIEF_FILE + ''' Keep the plan’s list of numbered statements, their kinds, labels and order, and the shared notation. \
For references to other sections, use only the plan's sections, numbered statements and shared displays. Start \
new labels with `eq:{id}-` or `subsec:{id}-`.
''' + RESEARCH_FILES + '''{papers}

Write the full text of each changed part to its corresponding file ({outputs}). Omit unchanged parts.{response}
'''
SECTION_PAPERS_FILES = '\n' + STUDY_FILE + '''
- The model articles for this section are {papers}. Read the study and both articles in full before rewriting prose. \
For a purely typographical correction, consult the relevant examples of typesetting.'''

REPAIR_PROMPT = '''Review the manuscript as a whole and address the problems assigned to you. You may edit \
any affected part. Keep the plan fixed.

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
- `paper.tex` shows the manuscript as it stands after any section repairs. {spans}
- `parts/` contains `abstract.tex` and one file per section.
- `findings.json` gives your assignment.

{kind}

## Use the plan and records to make the repair

- Follow `plan.json` for the numbered statements, their kinds, labels, order and proof locations, and the notation.
''' + RESEARCH_FILES + '''{papers}

For every part you change, write its complete new text as `output/<name>.tex` using its file name in `parts/`. \
Omit unchanged parts.{response}
'''
REPAIR_PAPERS = '\n' + STUDY_FILE + '''
- The plan assigns two articles to each existing section.
{papers}

Read the study and both assigned articles in full for each section whose prose you rewrite. For the abstract, use the two articles assigned to the introduction. For a purely \
typographical correction, consult the relevant examples of typesetting.'''

SECTION_FIELD = '''Set "section" to the label immediately after the relevant section heading, for example \
"sec:proof". Use "abstract" for the abstract. Use the empty string for a {finding} about the title, multiple \
sections or the paper as a whole.'''

READ_PROMPT = '''Read the whole article in `paper.tex` and its bibliography, `references.bib`. Report what you \
understood about the result and its proof, and where you had difficulty following the argument. Take the \
perspective of the intended reader described below.

{reader}

Use only these two files as evidence. Do not search elsewhere. A reader of the published article could look up \
a citation. Your task is to judge whether the article makes clear what the citation supplies and why it applies. \
You cannot verify the cited work from a bibliography entry. Consider only entries the manuscript cites.

If a step is missing, explain where you lost the argument. Distinguish what you could recover from the text \
from what you would have to supply yourself. This helps an editor identify what the reader still needs.

Report every place where a step does not follow, a proof misses a case, a definition comes too late or a term \
or symbol changes meaning. Flag broken references and forward references that require unavailable information. \
Include material out of place in a research article, such as an account of how the manuscript was produced. \
Distinguish a difficulty for this reader from personal taste. Continue through the whole paper.

Write one JSON object to `output/reading.json`.

- "understanding" is {{"main_result": "...", "proof": "..."}}. State in your own words what the paper proves, \
including hypotheses and conclusion. Trace the argument and identify the idea that makes it work.
- "findings" is an array of {{"where": "...", "section": "...", "quote": "...", "problem": "..."}}. Give the \
location, quote the manuscript exactly and explain the difficulty and what you needed there. For missing material \
quote the surrounding passage. ''' + SECTION_FIELD.format(finding='finding') + '''

Use [] only after reading the whole article and finding no problems.
'''

LIKENESS_PROMPT = '''Read `paper.tex` and its bibliography `references.bib` alongside the following \
''' + str(LIKENESS_PAPERS) + ''' articles in LaTeX.

{papers}

{section}

Do not search elsewhere or use other files to judge the manuscript.

Write `output/likeness.json`, a JSON object with two keys.

- In "likeness", describe in a few sentences what the manuscript has in common with the articles.
- In "departures", give one object per departure. Use [] only if you completed the comparison and found none.

Each departure has the form {{"where": "...", "section": "...", "quote": "...", "evidence": [...], "difference": "..."}}.

- In "where", identify the passage by part, section or numbered statement. For an omission say where the \
missing material belongs. ''' + SECTION_FIELD.format(finding='departure') + '''
- In "quote", copy the passage exactly from `paper.tex`. Use the empty string for an omission.
- In "evidence", give an array of {{"exemplar": "<file name without .tex>", "quote": "..."}}. Copy each passage \
exactly from its article. Include evidence from at least two articles for each departure.
- In "difference", explain how the manuscript departs from that practice and what a reader would expect there.
'''

COMPARISON_SCOPE = '''Use the method to judge whether a change of notation or an equivalent definition preserves the claim. \
An absorbed element appears within another statement, proof or passage without a number of its own. \
Limit your verdict to the assigned claims. Leave questions of placement, proof acceptance and eligibility \
outside this comparison.'''

COMPARE_PROMPT = '''Compare the numbered statements assigned to you in "{title}" against their elements. Decide whether each one \
expresses exactly the claim in its Lean declaration and carries any required direct citation.

''' + CONTEXT + '''

- `statements.json` lists {listed}. Work through the entries in order.
- `paper.tex` gives the definitions, notation and context. {spans}
- `paper-method.md` explains how to compare equivalent definitions and translate statements.
- `records.md` gives full records for the assigned elements and summaries of what their statements mention. \
Use `elements.md` to locate full records under `elements/` when you need another definition or explanation.

''' + COMPARISON_SCOPE + '''

Read each statement with the manuscript's definitions and notation. Compare it with the Lean declaration, \
including the defining expression for a definition. Translate the objects, hypotheses, quantifiers and \
conclusion in both directions. The two statements must express the same claim under the stated conventions. \
A weaker theorem can be true and still differ. For a change of indexing, check \
that corresponding indices give the same terms over the full range, including the endpoints. \
You have no independent copy of the original question for this check.

If the record gives a different statement in words, describe the discrepancy in "record_disagreement" even \
when the manuscript agrees with Lean. An absent statement in words does not count as a disagreement. A \
manuscript repair cannot change the record.

When the element identifies the result as taken from the literature, check the citation in the opening \
brackets of the statement against the supplied bibliography key and the location in "Literature". Report \
a missing or different citation as "differs" and give the expected details. A theorem cited inside a proof \
to derive the particular result serves a different purpose. This comparison cannot verify the source itself.

Write `output/comparison.json` as an array with one object per entry in the order supplied.

`{{"label": "...", "verdict": "same" or "differs", "difference": "...", "record_disagreement": "..."}}`

Give the exact difference for "differs" and an empty "difference" for "same". Leave "record_disagreement" \
empty when there is no disagreement to report.
'''

CHANGES_PROMPT = '''Judge the changes in `changes.json` against the current manuscript `paper.tex` and its \
bibliography `references.bib`. Read each changed passage in context. Each entry includes the earlier wording. Decide separately whether each change is sound and whether the changes together answer each finding.

An edit can improve the wording while losing a necessary step. A sound change can still leave the reported \
problem unresolved. The command uses your verdicts to decide which edits to undo and which problems remain open.

Use this description of the article's audience from the writing instructions.

{reader}

## Read the changes and the original reports

`changes.json` has two arrays. Start with "changes" to see the passages in manuscript order. Each entry gives \
a "change" number, the "part" ("abstract" or the section id after `sec:`), and the "lines" in `paper.tex`. For \
a deletion, "lines" identifies the line after which the text disappeared. Compare "before" and "after" in \
context. These are whole lines of source, so they can start or end mid-sentence. An empty "after" indicates \
a deletion.

The "findings" array within each change lists possible links to reported problems. It gives the numbers of \
findings that editors who changed this part marked as revised. A LaTeX correction may have no such links.

The top-level "findings" array pairs each reported revision with its original finding. Each entry gives its \
"finding" number, the "check" that raised it, the original report under "reported" and the editor's note under \
"repair". The array can be empty when the only changes correct LaTeX.

Use the type of check to interpret the evidence.

- A reader of the article alone reports a difficulty or error at a particular passage ("where", "quote", "problem").
- A reader comparing the article with published papers reports a departure from their practice and gives \
passages for comparison ("where", "quote", "evidence", "difference").
- A comparison of a numbered statement identifies its "label" and the "difference" from the underlying \
mathematical result. You have the report of the discrepancy but no independent copy of the research.
- A comparison of the running text identifies a passage ("quote") and a claim the evidence failed to support \
("difference"). This includes displays used outside their proofs. For a mathematical claim, "nearest" names \
the closest result in the research library. For an attribution, "source" gives a bibliography key and "nearest" \
is empty. The comparison checked positive attributions against quotations and claims of omission against \
observations in the records. You have only the report. Judge whether the edit addresses that problem without \
inferring how much of the work anyone read.

## Judge each change

Read enough of the manuscript to understand the notation and argument. For each change, compare "before" with \
the current text at the indicated lines. Read the surrounding paragraphs and follow the effects of the edit \
as far as they reach. Read the whole proof for a change within it. For a changed statement or definition, \
check its uses too. Judge soundness on all the following grounds.

- The argument still establishes every case it claims. A shorter proof can cover several cases at once. Check \
that none has silently dropped out, especially after a deletion or a change in the range of a parameter.
- Changes to statements, definitions and formulas preserve their meaning except where the finding calls for \
a correction. Check hypotheses, quantifiers, ranges and conclusions. An edit may restore a missing case or \
narrow an unsupported claim. Check that the argument still works with the corrected claim.
- Terms and symbols retain their meanings and are defined before use. Check for lost definitions and labels \
even when the reference to them is unchanged. Follow each new `\\ref`, `\\eqref` and `\\cite` to its target.
- The mathematics and LaTeX are correct as far as you can tell by reading. Leave personal preferences about \
style aside.

The numbers attached to a change suggest which findings it might address. Check the change against the \
reports and repair notes in the top-level array. List every finding the edit was meant to address, even if the attempt failed. Sharing a line \
with a reported problem is not enough. If the edit addresses none of the findings in the top-level array, give an empty array.

The command undoes an unsound change and all changes linked to it through one or more findings. Judge each \
change on its own merits even if another edit in the group would cause the command to undo it.

## Judge the response to each finding

For each finding, read the manuscript with all the edits in place. Do the changes together resolve the \
reported problem at the place the finding names? A sound change can leave a finding unanswered. Explain \
what remains wrong even if you expect the command to undo the change.

Judge each finding separately even when several quote the same words. After a cut, check that nothing left \
depends on the missing passage. A derivation can move unchanged into the only proof that uses it. Link both \
the removal and the insertion to the mathematical finding. Moving a passage does not resolve an unsupported attribution.

Base your judgments only on the three listed files. Do not search elsewhere.

Write `output/verdicts.json`, a JSON object with two keys.

Use the order and numbers in `changes.json` for both arrays.

- "changes" has one entry per change, {{"change": <number>, "sound": true or false, "findings": [<numbers>], \
"reason": "..."}}. List the findings the edit addresses or attempts to address. For an unsound change, use \
the manuscript's words to show what was lost, altered or made inconsistent. For a sound change, identify in \
one sentence what you checked.
- "findings" has one entry per finding, {{"finding": <number>, "answered": true or false, "reason": "..."}}. \
Explain what remains wrong for each unanswered finding. Otherwise "reason" may be empty.
'''

SKETCH_PROMPT = '''Sketch "{title}" (section `{id}`).{also} Work out what this section will need to establish. \
Give the proposed statements and formulas and identify any gaps in the library. Leave the prose for the writer.

**Plan for the finished section**

> {content}

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
''' + BRIEF_FILE + ''' The assignments in the brief describe what the writer will eventually put in the section. \
Use them to decide what to sketch.
''' + RESEARCH_FILES + '''
''' + STUDY_FILE + '''
- Read the study and both assigned examples, {papers}, in full.

Work through the proofs and the passages between them far enough to see what this section must assert. \
Before requesting a result, check the plan and records, including those for other sections. Start with \
the names and formulations you know from the canon. A result in another form may also supply what you need.

Sessions sketch their sections independently. Use the order in the plan to decide which section \
should request a shared result. A standalone draft stops after the sketch comparisons. \
When preparing a publication package, the team can try to prove missing results before writing the article.

## What to include in `output/sketch.json`

Return one object with three arrays. List the numbered statements under "statements", displays used as results \
under "formulas" and requests for other missing claims under "assertions". Give [] for an empty array. Use the \
plan's notation and LaTeX, doubling each backslash in JSON.

For each gap, use the canon’s terminology to state what the paper needs and how it differs from the available result.

- In "wanted", give the exact claim in enough detail for a researcher who has the library but no sketch to formalise it.
- In "has", say what the closest element establishes.
- In "reason", explain how the paper would use the requested form.

A sharper bound or a different range may matter to a later proof. \
Even a weaker claim can require a new declaration if a numbered statement needs just some of the \
conclusions of a longer result. Request only what the exposition needs.

### Numbered statements

"statements" contains one object per numbered statement assigned here, in order. Use \
{{"label": "...", "text": "...", "gap": null}}. Put the plan's label in "label". In "text" give the complete \
statement with every hypothesis, without the environment or label. Start from the record and follow the method's \
section "Matching a numbered statement to its declaration". Keep "gap" null for exact agreement. \
If the paper needs a different statement, give the proposed text and set "gap" to \
{{"wanted": "...", "has": "...", "reason": "..."}}.

### Displays used as results

Include a display if the paper refers to it outside the argument where it appears. A display in a proof \
qualifies if another proof or the running text refers to it. A display in running text used by a proof also \
qualifies. Omit lines of a calculation used only within one proof.

For each entry in "formulas" use {{"label": "...", "host": ..., "text": "...", "element": ..., "gap": null}}.

- Use the planned label for a shared formula. Sketch it only in the section that displays it. For a new formula \
use `eq:{id}-` followed by lowercase letters, digits and hyphens. Other sections can refer to it only if the final \
plan lists it as shared.
- Give the formula without its environment under "text". If a proof in this section contains the display, set \
"host" to the label of the numbered statement being proved. For a display in running text use null.
- If an element states the formula exactly, give its name in the formula's "element" field and set "gap" to \
null. An absorbed step can supply the formula.
- If no element states the formula exactly, set the formula's "element" to null. Under "gap" give \
{{"element": "...", "wanted": "...", "has": "...", "reason": "..."}}. Here "element" names the closest result \
so the editor can see what is missing. Use the other three fields as for a statement.

### Other missing claims

For other claims that the section needs but the library cannot support, give each request in "assertions" as \
{{"host": ..., "element": "...", "wanted": "...", "has": "...", "reason": "..."}}, with "host" as for a formula and \
"element" the element that comes nearest. The method's section "What the running text asserts" says what the paper may \
assert outside its numbered statements. A claim in prose needs no gap if one element covers it, even as a special \
case or a weaker consequence. Check claims of sharpness and consequences that draw on several elements. Exclude \
textbook facts, explanations of what the section does and intermediate steps used within a single proof. Give [] \
if there are no assertions to request.

### A step shared by two proofs

Check the records for a nontrivial step that two proofs need but no element states. Ask for it once, in the \
section containing the first derivation in manuscript order. Put a displayed result under "formulas" with a gap, \
or another shared result under "assertions". Give the shared fact under "wanted", the label of the statement \
whose proof first derives it under "host", and identify both proofs in "reason". If the library cannot supply \
the result, the writers will have to derive it separately in each proof. A reference from one proof to a \
display in the other would use the display as a result without the necessary support.

The method's section "Drafting the statements and formulas" explains how the requests are handled.

Leave the exposition and proofs to the section writers. Use only the assigned files as evidence.
'''

DRAFT_COMPARE_PROMPT = '''Compare the proposed statements and formulas for "{title}" with their elements. At this stage \
there is only a draft. A difference can be a mistake in the sketch or a deliberate request for a \
result the library lacks. In a publication package the team can try to prove that result before writing begins. \
Your task is to judge what the supplied elements say now.

''' + CONTEXT + '''

- Read `paper-method.md` for the conventions, the standard of exact agreement and the purpose of a gap.
- `statements.json` gives the label and kind of each entry, its element, the record and Lean statements, the \
proposed text ("draft_statement") and the sketcher's request ("declared_gap", null if none).
- `records.md` gives full records for the assigned elements and summaries of other elements mentioned in their \
statements. Use `elements.md` to find individual files in `elements/` when you need more detail.
- `plan.json` contains the plan’s complete notation table. Use it to interpret the symbols and conventions.

''' + COMPARISON_SCOPE + '''

Compare "draft_statement" with the statement of the element, even when the sketcher expects a difference. Check \
the objects, hypotheses, order of quantifiers, ranges and conclusion. A change of notation or convention must \
preserve meaning, including at the endpoints. Use the Lean declaration when the record lacks a statement or the \
two disagree. Report a disagreement in "record_disagreement" whatever your verdict on the sketch.

Give "same" for exact mathematical agreement. This drops any declared gap. Leave "difference" and "text" \
empty and set "partial" to false.

Otherwise give "differs" and describe each discrepancy precisely in "difference". Check "declared_gap" for that entry.

If "declared_gap" contains a request, include any discrepancies the request leaves out. Leave "text" empty \
and set "partial" to false. The draft keeps the proposed text and the request unchanged.

If "declared_gap" is null, distinguish two cases.

- If the only mathematical difference is that the sketch omits some conclusions of a composite result, \
set "partial" to true. \
Identify the retained and omitted conclusions in "difference". Leave "text" empty so the draft can request a \
declaration of just the retained conclusions.
- Otherwise set "partial" to false and supply the complete corrected statement or formula under "text" in the \
plan's notation. A correction is needed if the sketch changes a retained conclusion, specialises a parameter \
or narrows a range. Check your correction carefully. It can reach the writer without another comparison.

Write `output/comparison.json` as an array with one object per entry in the order supplied.

`{{"label": "...", "verdict": "same" or "differs", "difference": "...", "text": "...", "partial": true or false, \
"record_disagreement": "..."}}`

Leave "record_disagreement" empty when there is no disagreement to report.
'''
# Why a drafted text that states only some of the parts of its element is a gap, in the words of the gap (Paper.draft).
PARTIAL = ('The paper needs only some conclusions of this result. To match one declaration exactly, the paper '
           'needs a declaration stating just those conclusions. Derive it from the full result.')

PLAN_REPAIR_PROMPT = '''Repair the draft plan so the writers can use it with the current library.{title_rule} \
Keep the original argument and selection of model articles. Preserve the choices behind the sketches \
wherever the reported problems allow.

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
- `plan.json` shows how the command adapted the draft plan. Read `carried.md` for the changes it made.
- `problems.md` explains why the adapted plan failed its checks. Address every problem listed there.
- In `draft.json`, "statements" and "formulas" give the proposed texts, labels and corresponding elements. \
Ignore entries marked "cut" and check the rest against the current materials. \
The optional "instances" array describes how to specialise general theorems. The optional "attributions" array \
pairs record sentences with quotations. Neither field substitutes for a source in the current record.
- Read `materials-digest.md` to see which elements are available now. It marks any elements included solely \
for a draft request. For a theorem credited to a source, the materials follow the dependencies of its \
statement alone. Open the files named in `elements/` to check any change of claim, \
source or proof location.
- `study.md` describes the articles chosen for the draft. The articles themselves are absent. Copy the top-level \
"exemplars" array from the supplied `plan.json` exactly, including its order. Keep the assignments for existing \
sections. For a new section choose ''' + str(SECTION_PAPERS) + ''' of the plan's articles from the study.

Keep labels tied to their drafted texts. Check what a \
change to a proof or a shared display would mean for the sections that use it. If an element \
has no valid placement, consider its weight and its use in the argument, following the method's section \
"Which elements receive a number". For a replacement, specify the element that takes its place.

Write the complete plan to `output/plan.json`. If the plan includes "citations", keep only requests for \
elements still present whose records still lack a source.

{plan_keys}

Leave the writing to the section writers.
'''

# What the resolving session is told of the title of the paper. In a run by itself it may change the title, as it
# may change the title of a section. In a run that keeps its title (produce, `keep_title`) the prompt names the
# titles of the sections alone among what the session may change, and says among what stays that the title of the
# paper does, why, and how a finding about it is answered.
RESOLVE_TITLES = {False: 'the title of the paper or of a section', True: 'the title of a section'}
RESOLVE_TITLE_KEPT = ''' Keep the paper's "title" exactly as given in `plan.json`. The frozen project metadata \
already carries that title. Answer a request for a different paper title with "kept" and explain this constraint.'''

RESOLVE_PROMPT = '''Resolve the remaining findings from readings of the article. Earlier repairs had to keep the plan. You can \
reorganise the paper when a local correction would leave the difficulty in place. Each finding needs a change or \
a reason the user can assess without seeing this folder.

''' + CONTEXT + '''

''' + METHOD_BEFORE_CHECKS + '''
- `plan.json` is the current plan. Check the effect of any proposed change on the other sections.
''' + RESEARCH_FILES + '''
- `parts/` contains `abstract.tex` and one file per section.
- `paper.tex` shows the assembled manuscript. {spans}
- `findings.json` contains the remaining problems under "findings". Its "understanding" field gives the most \
recent reader’s account of the result and proof, or null when none is available.{papers}

## Decide what still needs work

Each entry in "findings" gives a "finding" number, the "check" that raised it and the original report under "reported". \
A reader working from the article alone describes an error or difficulty ("where", "quote", "problem"). A \
reader comparing it with published articles gives passages that illustrate a difference in practice ("where", \
"quote", "evidence", "difference").

Where a finding carries "open_because", read why it remains open. An earlier editor may have kept the text \
or reported an edit that left the passage unchanged. The command can also undo edits after a failed check. \
Even a sound revision can leave the reader's difficulty unresolved. For a comparison with published papers, \
the series may simply have ended before enough readers could confirm the repair.

Read the current manuscript before deciding what still needs work. Earlier findings and the reader's account \
can predate later changes. Trace the problem to its cause and check every passage that depends on it. You may \
rewrite a passage, a proof or a whole part. You can also reorganise sections, change {titles}, adjust shared \
notation or reconsider which elements need numbers and where they belong. Keep the main result and the \
settling statement numbered. Let the method and the needs of this argument guide the choice.

Preserve what every statement says. Each numbered statement must still express exactly one element. Check \
the running text and displays used outside their proofs against the method's section "What the running text \
asserts". The exceptions for textbook facts and intermediate steps within a proof still apply. The library is \
fixed. Cite only works in `references.bib`. Keep all references to formal verification out of the article. Follow \
the method even where an example does otherwise.{title_kept}

Keep the text if the reader misread a clear passage or the requested change would violate the method or \
alter the mathematics. If another edit has already addressed the problem, identify the passage that answers \
it and report "kept". Otherwise fix the problem everywhere it occurs. Use the published articles to understand \
the convention at issue. Do not copy or paraphrase their sentences.

## Return the revised article and your decisions

- For every part you change, write the complete new text as `output/<name>.tex` using the name in `parts/`. \
For a new section use `output/<id>.tex` with its new id. Omit unchanged parts.
- If the plan changes, write the complete revised plan to `output/plan.json`. Otherwise omit this file.
  - Update the plan for any change to statement order, kind, label, proof location or notation, for any permitted \
change to {titles}, and for any new, combined or removed sections. Omit removed sections and their parts.
  - If you remove a number, move the entry from "statements" to "others" with the appropriate treatment and \
location. Use "absorbed" for a step incorporated into a proof and "cited" for a result cited in running text.
  - Copy the top-level "exemplars" array from the supplied `plan.json` exactly, including its order. Choose \
''' + str(SECTION_PAPERS) + ''' of those papers for each new section. Use `study.md` to judge the fit of any \
article you did not receive in full.
- Write `output/response.json` as an array in the order of `findings.json`. Give one object for each finding, \
{{"finding": <number>, "action": "revised" or "kept", "note": "..."}}. For "revised", say what changed and \
where. For "kept", give the user a reason they can assess without the session files.

{plan_keys}

Check any rewritten proof against its record step by step. If the revised manuscript passes the command’s checks \
and a part has changed, another reader will assess the article. Statement comparisons and checks on running text cannot establish \
the validity of the written proof. Use only the supplied files.
'''

COVER_PROMPT = '''Check the running text of "{title}"{scope} for unsupported claims. Make your own assessment using only the \
supplied evidence. Another assignment covers the numbered statements. A repair session may use your report \
to cut, reword or move a passage.

''' + CONTEXT + '''

- Read `paper-method.md` for the reader's background, the rule for assertions in running text and the treatment \
of work from the literature.
- `text.json` lists the passages to check. Each has an "entry" number, a "kind", a "part" (the section id{abstract}), \
line numbers in `paper.tex` and the text. The entries cover running text outside proofs and numbered statements, \
plus displays inside proofs that other passages refer to. For those displays, follow the references to the \
listed "labels" to see how the paper uses each formula as a result.
- `records.md` gives full records for this section and summaries of the other elements. It includes the \
plan’s instructions to the writers. Use them to locate possible support, then check the claim as it appears \
in the manuscript.
- `elements/` holds the full record of every element, one file each, and `elements.md` lists the elements with their \
files. Open one when the statement in `records.md` does not settle whether an element covers an assertion.
{attributions}- Use `paper.tex` to read each passage in context and check the definitions and notation. {spans}

For each entry, identify every mathematical assertion about the objects of the \
paper, including claims that something exists, fails or cannot be improved. Use the method’s section "What the running text asserts" to \
distinguish mathematical claims that need support from explanations and textbook facts that need none. \
Leave questions of style aside.

For each claim that needs support, look for one element that states the claim or a stronger result. Read both \
in the notation of the manuscript. Check that the element applies in every case the passage claims, including \
the endpoints, and that its conclusion suffices. If the record and the Lean statement disagree, use the Lean \
statement. A proof of a bound alone need not show that the bound is sharp.

Report every such claim that no single element covers, even if it follows easily from two results together. \
Separate distinct claims even when they share a sentence. Quote enough of the entry to locate the claim again. \
Later editors use that quotation to find the text, and a phrase repeated elsewhere can be hard to distinguish.{main}

{literature}

Write `output/coverage.json` as an array with one object per unsupported claim. Return [] if each claim \
that needs support is covered by a single element{sourced}.

`{{"entry": <number>, "quote": "...", "asserts": "...", "nearest": "...", "difference": "..."}}`

Copy the sentence or formula exactly from the entry into "quote". In "asserts" state the claim in a sentence. \
For a mathematical finding, give the closest element's name in "nearest". Explain precisely what the passage \
claims beyond that element in "difference".{source}
'''
# Only a nonempty list of paired quotations and record sentences enables the attribution check.
COVER_LITERATURE = ('No source passages are supplied for this comparison. Do not judge attributions to the '
                    'literature. Still check any mathematical claim about the objects of this paper.')
COVER_ATTRIBUTIONS = '''Check attributions separately. The evidence in `attributions.json` comes from earlier \
source checks. Each entry gives a bibliography key ("key"), the element ("declaration"), a sentence from its \
record ("sentence"), the location in the source ("place") and the quoted passage ("quote"). Treat those \
entries as the available evidence. They do not tell you how much of each work anyone read.

Review the assigned entries for claims about a cited work, including its terminology, results, tables and \
numbering. Read each citation in context to see what the authors attribute to the work. A bibliography key alone \
cannot tell you that. Check a positive attribution against a quotation from \
the specified location, or from anywhere in that work when no location is specified. For a claim that the work \
omits something, require the same observation in a supplied record sentence for that work.

Report every unsupported attribution, including one about a work with no evidence in the file. If the sentence \
also asserts mathematics, check that assertion independently against the elements. Give separate findings when \
both checks fail.'''
COVER_SOURCE = (' For an unsupported attribution, replace "nearest" with "source" and give the work’s key from '
                'references.bib. In "asserts", identify the specific attribution. In "difference", explain what the '
                'supplied evidence fails to support. For a claim about an omission, give the limits of the '
                'observation in the record or say that no such observation was supplied.')

# What the session that covers the first section is told about the abstract, which states the main result.
COVER_ABSTRACT = '''

The abstract is among the entries. Check its account of the main result against `{name}`. The abstract may \
state only part of the theorem in words. Every case it claims must be covered by that element. A reader who sees \
only the abstract cannot supply a missing restriction from the body of the paper. If the theorem starts at \
$n \\ge 1$, a claim for every nonnegative integer would also include zero. Report any such overstatement with \
`{name}` under "nearest". Check the other assertions in the abstract as you would any other running text.'''

PLACE_PROMPT = '''Locate the unnumbered material listed in `placed.json`. The command will put your observations alongside \
the planned locations in `correspondence.json` so that a reader can find the mathematics after revisions. Report \
what remains in the manuscript, even if it differs from the plan.

''' + CONTEXT + '''

Read `paper.tex` for the actual text. {spans}

Each entry in `placed.json` gives the "element" name, its "statement" in words or, if unavailable, in Lean, \
and its "treatment". Use "planned" as a starting point.

- For "absorbed", the plan lists the labels of numbered statements whose text or proofs incorporate the \
element, or section labels such as `sec:tools` for appearances in running text.
- For "cited", the plan gives the label of the section that cites the result in running text.

Use `elements.md` to locate full records in `elements/` whenever the statement alone leaves doubt about what \
to look for.

Look throughout the manuscript for the mathematical content of each element. An absorbed step can appear \
as a line of calculation and a definition can appear in the notation. Report every occurrence, even when \
the authors have reversed the sides of an equality. Two passages can state the same result without using \
the same proof. For a citation, look for the result itself and its attribution. A reference to the same \
work for another purpose does not locate the result.

Use "found": true even for a partial match. Explain exactly what survives if the text states only part of \
the result, gives a stronger or weaker form, uses it elsewhere or proves it instead of citing it. Use \
"found": false only when you found none of the content anywhere. In that case describe what now appears \
at the planned location. These observations go to the reader without a further repair.

Write `output/placement.json` as an array with one object for each entry of `placed.json` in the same order.

`{{"element": "...", "found": true or false, "where": "...", "note": "..."}}`

- For "where", list all locations in manuscript order, separated by semicolons. Give the section label or \
`abstract`. For a numbered statement or its proof, append a comma and the statement label, as in \
`sec:tools, lem:step`. Leave "where" empty if "found" is false.
- In "note", explain any change in location or mathematical content. For a missing element, say what now \
appears at the planned location. Leave the note empty only for a complete match in the planned locations.

Leave the manuscript unchanged.
'''

REMOVE_PROMPT = '''Remove the unsupported claims identified in `removals.json`. This pass only deletes material. \
Check that the remaining argument holds together, since the revised prose gets no routine reading afterwards.

Read the assembled manuscript in `paper.tex`. Locate the passages to cut in the files under `parts/`. {spans}

Each numbered entry in `removals.json` is a finding. Use "part", "where" and "quote" to locate the passage. \
Read the claim under "asserts" alongside the quoted text. "nearest" names the closest result in the research \
library. It is empty for an attribution to a cited work. Base the cut on the findings and the manuscript.

Several findings can concern one sentence. One cut can address them all. The command checks each quotation \
against the entire text selected for comparison, ignoring differences in whitespace. Look for repeated words \
across parts. Remove every unsupported occurrence and check what depends on it. The same words elsewhere \
can still cause a rejection. Do not delete unrelated mathematics to clear that check.

- In the abstract and other text outside proofs and numbered statements, remove the unsupported claim. \
If the quotation includes a separate, supported claim, preserve it when you can do so by deletion alone.
- For a displayed formula inside a proof, keep the formula in that proof. The program includes the formula \
itself in the comparison as long as it finds a reference to it outside that proof. Delete all such references, \
including any in other proofs or sections, and the sentences that depend on them.

Remove any sentence that only refers back to what you cut. Trim stray connectives and check that each sentence \
still reads naturally. Do not rephrase the claim or add an explanation of the cut. Leave every numbered statement \
and all unrelated text unchanged. If you cannot remove the claim without leaving a gap in a proof, \
preserve the necessary steps even if the command rejects the submission.

Check that each edited passage is shorter and that no listed formula in a proof still has an outside reference. \
For each part you change, write the complete revised text to `output/<name>.tex` using its file name from `parts/`. \
Omit unchanged parts. Use only the supplied files.
'''

RESTATE_PROMPT = '''Restate only the numbered statements in `statements.json`. Their last comparison found differences from the \
elements they represent. Adjust the corresponding proofs where necessary.

''' + CONTEXT + '''

- Read `paper-method.md` for the criteria and conventions that apply to this correction. Use `paper.tex` \
for the existing labels, notation and proof locations. You have no separate plan or original problem statement.
- `statements.json` identifies each statement by "label" and "number" and names its "element". Compare \
"paper_statement" with the written "record_statement" and the declaration in "lean_statement". Read \
"difference" for the discrepancy reported in the last comparison.
- `records.md` gives the assigned records in full. Use `elements.md` to locate other records under `elements/`.
- Each file in `parts/` corresponds to a range of lines in `paper.tex`. {spans}

For each entry restore the exact objects, hypotheses, quantifiers, ranges and conclusion of the element. \
Start from "record_statement". Use "lean_statement" when the words are absent or disagree with the declaration. \
Keep the manuscript's notation, environment and label.

You have no separate bibliography. For a direct citation, check the work and location against the record in \
`records.md`. Correct any reported discrepancy using the bibliography key in the record and the location \
given under "Literature", if supplied.

Check each proof against the corrected statement, including a proof deferred to another section. Change the \
proof only as needed to establish that exact statement. Leave other proofs, unlisted statements and all running \
text unchanged, even if a corrected definition affects them. The program will request a comparison of all numbered \
statements in the revised manuscript. That comparison does not check the proofs.

Write the complete new text of each part you change as `output/<name>.tex`, with the file name it has in `parts/`. \
Omit unchanged parts. The command compares statement text after removing labels and comments and normalising \
whitespace. Every listed statement must change. Other numbered statements and running prose must retain their text.
'''


# ----------------------------------------------------------------------------- the run

def changed_materials(stored, fresh):
    """In what the materials on which the proof of the root rests now differ from those a run was started with;
    empty when in nothing.

    Compared are the root, the main result with the declaration that settles the root and the declarations of a
    draft ("main", "settles", "further"), the axioms, and the elements with their records. Nothing else is. The
    revision counts the publications of the instance, "identifiers" names every declaration and module of the
    instance, and the bibliography, the account of the problem as a whole and what the root's record says of the
    literature of the problem ("root_literature") belong to the whole research. A
    publication that changes nothing the proof of the root rests on can change each of these, and the run goes on
    with them as materials.json holds them, which is what a run that was not stopped does."""
    fresh = json.loads(json.dumps(fresh))
    found = [f'"{key}"' for key in ('root', 'main', 'settles', 'further', 'axioms', 'allowed_axioms')
             if stored.get(key) != fresh.get(key)]
    old, new = ({element['name']: element for element in materials['elements']} for materials in (stored, fresh))
    for words, names in (('elements no longer in the materials', [name for name in old if name not in new]),
                         ('new elements', [name for name in new if name not in old]),
                         ('elements whose record or standing changed', [name for name in old if name in new and old[name] != new[name]])):
        if names:
            found.append(f'{words}: ' + ', '.join(names[:10]) + (f' and {len(names) - 10} more' if len(names) > 10 else ''))
    if not found and list(old) != list(new):
        found.append('the order of the elements')
    return found


def same_canon(out, stored, fresh, lost):
    """Stop when the materials that the canon gives now are not those that the run in `out` was begun with.

    `lost` says, as a clause of the message, what cannot be done for that reason."""
    differing = changed_materials(stored, fresh)
    if differing:
        raise Stop(f'The current materials differ from {out / "materials.json"}, so {lost}. '
                   'Start a new run in a new folder. Differences: ' + '; '.join(differing))


def part_lines(text):
    """The lines of a part as `assemble` puts them into paper.tex."""
    return text.strip('\n').split('\n')


def line_range(first, last):
    return f'line {first}' if first == last else f'lines {first} to {last}'


def part_spans(spans, names=None):
    """Map the supplied part files to lines in paper.tex. Omit `names` to list every part."""
    return 'Use these line numbers to locate each part.\n' + '\n'.join(
        f'  - `parts/{name}.tex` — {line_range(a, b)}'
        for name, a, b in spans if names is None or name in names)


def written_parts(folder, names):
    """The texts of the parts among `names` that `folder` holds as <name>.tex, by name; an empty file is no part."""
    texts = {name: read_file(folder / (name + '.tex')) for name in names if (folder / (name + '.tex')).is_file()}
    return {name: text for name, text in texts.items() if text.strip()}


def changed_passages(before, after):
    """The passages in which two texts of one part differ, each as (i1, i2, j1, j2): the lines i1 to i2 - 1 of the
    text before became the lines j1 to j2 - 1 of the text after, counted from 0 in `part_lines`.

    A passage is a run of lines. Two runs of changed lines belong to one passage when no empty line stands in the
    unchanged lines between them, so that the changes of one paragraph are never divided between two passages: a
    passage can then be read, and put back as it was, by itself."""
    old, new = part_lines(before), part_lines(after)
    passages = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        if passages and all(line.strip() for line in new[passages[-1][3]:j1]):
            passages[-1] = (passages[-1][0], i2, passages[-1][2], j2)
        else:
            passages.append((i1, i2, j1, j2))
    return passages


def with_passages_undone(before, after, undone):
    """The text after, with the passages of `changed_passages` whose positions are in `undone` as they were before."""
    passages = changed_passages(before, after)
    if all(position in undone for position in range(len(passages))):
        return before
    old, new = part_lines(before), part_lines(after)
    lines, at = [], 0
    for position, (i1, i2, j1, j2) in enumerate(passages):
        lines += new[at:j1] + (old[i1:i2] if position in undone else new[j1:j2])
        at = j2
    return '\n'.join(lines + new[at:]) + '\n'


def chosen_numbers(text, count):
    """The numbers that --open-findings was given, as in "2,5-7"; every number of the list for "all"."""
    if text == 'all':
        return list(range(1, count + 1))
    numbers = set()
    for piece in text.split(','):
        match = re.fullmatch(r'\s*(\d+)\s*(?:-\s*(\d+)\s*)?', piece)
        if not match:
            raise Stop(f'--open-findings takes the numbers of the findings as its dry run lists them, such as 2,5-7, or '
                       f'nothing for all of them; it was given "{text}". The instance comes before the options')
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise Stop(f'--open-findings {text}: the run has {counted(count, "open finding")}, numbered from 1 to {count}')
        numbers.update(range(first, last + 1))
    return sorted(numbers)


def size(files, wanted):
    """The bytes of the files of a session whose names `wanted` accepts."""
    return sum(len(text if isinstance(text, bytes) else text.encode('utf-8')) for name, text in files.items() if wanted(name))


def answered_each(response, count, actions=('revised', 'kept')):
    """Check the local finding numbers before mapping the answers to the full list."""
    return len(response) == count and all(
        isinstance(r, dict) and type(r.get('finding')) is int and r['finding'] == number
        and r.get('action') in actions and is_text(r.get('note'))
        for number, r in enumerate(response, 1))


def read_draft(folder):
    """The plan, the account of the papers and the draft that a folder holds for --from-draft; stops when it holds none."""
    folder = Path(folder)
    missing = [name for name in ('plan.json', 'study.md', 'draft.json') if not (folder / name).is_file()]
    if missing:
        raise Stop(f'{folder} is missing the following draft files: ' + ', '.join(missing))
    try:
        plan, draft = (json.loads(read_file(folder / name)) for name in ('plan.json', 'draft.json'))
    except ValueError as exc:
        raise Stop(f'the draft in {folder} cannot be read: plan.json or draft.json is not JSON ({exc})')
    study = read_file(folder / 'study.md')
    lists = lambda holder, keys: isinstance(holder, dict) and all(
        isinstance(holder.get(key), list) and all(isinstance(entry, dict) for entry in holder[key]) for key in keys)
    if not lists(plan, ('sections', 'statements', 'others')) or not lists(draft, ('statements', 'formulas', 'gaps')) \
            or not study.strip():
        raise Stop(f'Invalid draft in {folder}. Check plan.json for "sections", '
                   '"statements" and "others" and draft.json for "statements", "formulas" and "gaps". Use arrays of '
                   'objects for all six fields. Include a nonempty study.md.')
    # Two lists that whoever brought the draft to the library may have added: the results that are an instance of
    # a cited general theorem (instance_lines), and what the cited works say at the places the records cite
    # (Paper.cover_section). Each is optional, and each has a fixed form.
    for key, fields in (('instances', ('element', 'key', 'where', 'states', 'specialisation')),
                        ('attributions', ('key', 'declaration', 'sentence', 'place', 'quote'))):
        entries = draft.get(key, [])
        if not isinstance(entries, list) or not all(
                isinstance(entry, dict) and all(is_text(entry.get(field)) for field in fields)
                for entry in entries):
            raise Stop(f'In {folder / "draft.json"}, use an array of objects for the optional "{key}" field. '
                       'Each object needs a nonempty string for each of these fields: ' + ', '.join(f'"{field}"' for field in fields))
    return plan, study, draft


def carried_plan(materials, plan, draft):
    """The plan of a draft carried over to the materials as they are now, and what was changed in it, as sentences.

    Between the draft and the paper the library changed: declarations were added to close the gaps of
    the draft, others were renamed or removed, and sources were entered into records. The draft says,
    for each statement, which element states it now, and for each gap which declaration closed it.
    The script does what follows from that without a decision. An element that is no longer among the
    materials leaves the plan, and so does a statement that the draft marks as cut. A statement that
    another declaration now states names that declaration, under its kind and label. The element it
    named before is recorded as not stated, with the new one in its place, when its proof names the
    new one; otherwise it is absorbed into the numbered statements that name it, since the paper no
    longer states it and their proofs still use it. A declaration that closed a gap of a formula or of
    an assertion is absorbed where the gap stood: into the numbered statement in whose proof the gap
    stood when that statement's element rests on the declaration, and otherwise into the running text
    of the gap's section. A statement whose element now has a source is cited, and one whose element
    lost its source is proved again. The materials can also include declarations reached only
    through draft requests (extract). Whatever this leaves wrong,
    such as an element that the library gained and the plan does not mention, the check of the plan
    reports."""
    elements = {element['name']: element for element in materials['elements']}
    plan = json.loads(json.dumps(plan))
    notes, statements, renamed = [], [], {}
    drafted = {entry.get('label'): entry for entry in draft['statements']}
    gaps = {gap.get('id'): gap for gap in draft['gaps']}
    for item in plan['statements']:
        label, before = item.get('label'), item.get('element')
        entry = drafted.get(label, {})
        if entry.get('cut'):
            notes.append(f'The draft cut `{label}`. The plan drops its numbered statement.')
            continue
        name = gaps.get(entry.get('gap'), {}).get('closed_by') or entry.get('element') or before
        if name not in elements:
            notes.append(f'The plan omits `{label}` because `{name}` is missing from the current materials.')
            continue
        if name != before:
            renamed[before] = name
            notes.append(f'The label `{label}` now refers to `{name}` in place of `{before}`.')
            item['element'] = name
        if elements[name]['kind'] == 'statement':
            if elements[name]['source'] and item.get('proof') != 'cited':
                item['proof'] = 'cited'
                notes.append(f"The record for `{name}` now gives `{elements[name]['source']}` as its source. "
                             f"The plan calls for a citation in place of a proof of `{label}`.")
            elif not elements[name]['source'] and item.get('proof') == 'cited':
                del item['proof']
                notes.append(f"The record for `{name}` no longer gives a source. The plan now puts the proof "
                             f"immediately after `{label}`.")
        statements.append(item)
    placed = {item['element'] for item in statements}
    ids = [section.get('id') for section in plan['sections']]
    others = []
    for item in plan['others']:
        name = item.get('element')
        if name not in elements:
            notes.append(f'The plan omits `{name}` because it is missing from the current materials.')
            continue
        if name in placed:
            continue
        if isinstance(item.get('into'), list):
            into = [renamed.get(target, target) for target in item['into']]
            item['into'] = list(dict.fromkeys(target for target in into if target in ids or target in placed))
        if item.get('by') in renamed:
            item['by'] = renamed[item['by']]
        others.append(item)
        placed.add(name)
    for before, name in renamed.items():
        if before not in elements or before in placed:
            continue
        if replacement_shown(elements[before], elements[name], elements):
            others.append({'element': before, 'treatment': 'not_stated', 'by': name,
                           'reason': 'The element named in "by" now has the numbered statement that the draft '
                                     'assigned to this element.'})
            notes.append(f'The plan replaces `{before}` with `{name}`.')
        else:
            # The dependency and statement checks found no link to the replacement.
            users = [item['element'] for item in statements
                     if before in elements[item['element']]['uses'] + elements[item['element']]['mentions']]
            if not users:
                notes.append(f'`{before}` has no place in the plan. The adapted plan now assigns its label to `{name}`. '
                             f'The materials show no direct use of `{name}` in the proof of `{before}` and no direct use '
                             f'of `{before}` by a numbered element.')
                continue
            others.append({'element': before, 'treatment': 'absorbed', 'into': users,
                           'reason': 'The plan now assigns the original label to another element. '
                                     'Include this element where the argument still needs it.'})
            notes.append(f'`{name}` now has the number planned for `{before}`. The plan incorporates `{before}` into '
                         + ', '.join(f'`{user}`' for user in users) + '.')
        placed.add(before)
    hosts = {item['label']: item['element'] for item in statements}
    for gap in draft['gaps']:
        name = gap.get('closed_by')
        if gap.get('kind') == 'statement' or name not in elements or name in placed:
            continue
        # Into the statement in whose proof the gap stood, when its element rests on the declaration; otherwise
        # into the running text of the section of the gap.
        host = hosts.get(gap.get('host'))
        target = host if host and name in reached(elements, host) else gap.get('section') if gap.get('section') in ids else None
        if target is None:
            notes.append(f"`{name}`, which closed the gap {gap.get('id')}, has no place in the plan: the original "
                         'section is missing')
            continue
        others.append({'element': name, 'treatment': 'absorbed', 'into': [target],
                       'reason': 'The draft identifies this element as supplying the result '
                                 'requested here.'})
        placed.add(name)
        notes.append(f"`{name}`, which closed the gap {gap.get('id')}, is absorbed into `{target}`")
    plan['statements'], plan['others'] = statements, others
    for entry in plan.get('notation') or []:
        if isinstance(entry, dict) and isinstance(entry.get('elements'), list):
            entry['elements'] = [renamed.get(name, name) for name in entry['elements'] if renamed.get(name, name) in elements]
    if isinstance(plan.get('citations'), list):
        plan['citations'] = [entry for entry in plan['citations'] if isinstance(entry, dict)
                             and entry.get('element') in elements and not elements[entry['element']]['source']]
    if isinstance(plan.get('displays'), list):
        # Both the displaying section and its readers get the formula from the plan.
        # A comparison can change or cut the draft text while the original plan survives.
        formulas = {(item.get('section'), item.get('label')): item for item in draft.get('formulas', [])}
        displays = []
        for entry in plan['displays']:
            if not isinstance(entry, dict):
                continue
            label = entry.get('label')
            formula = formulas.get((entry.get('section'), label), {})
            if formula.get('cut'):
                notes.append(f'The draft cut `{label}`. It is no longer a shared display.')
                continue
            name = formula.get('element') or renamed.get(entry.get('element'), entry.get('element'))
            if name not in elements:
                continue
            current = {**entry, 'element': name}
            if is_text(formula.get('text')):
                current['formula'] = formula['text']
            if current != entry:
                notes.append(f'The shared display `{label}` now uses the draft text and element `{name}`.')
            displays.append(current)
        plan['displays'] = displays
    return plan, notes


def judged_in_order(verdicts, labels):
    """Whether a comparison gives one verdict for each of `labels`, in their order: "same", or "differs" with the difference."""
    return ([v.get('label') if isinstance(v, dict) else None for v in verdicts] == labels
            and all(v.get('verdict') in ('same', 'differs') for v in verdicts)
            and all(is_text(v.get('difference')) for v in verdicts if v['verdict'] == 'differs'))


class Paper(Sessions):
    """One run of the command: its folder, what it was given, what the sessions made, and the log."""

    def __init__(self, instance, out, tex, choice, parallel=PARALLEL, dry=False, gate=None):
        super().__init__(instance, out, parallel, dry, gate)
        chosen = {'model': choice.get('model') or self.writer['model'], 'effort': choice.get('effort') or self.writer['effort']}
        # The readings and the comparison come, where the settings name one, from the model that reviews.
        self.writer = chosen
        if choice.get('model'):
            self.assessor = chosen
        # A model that names no provider, or an effort that its CLI does not take, is refused here, before the run
        # has written anything; a session would fail on it only when the folder of the run is already begun.
        for each in (self.writer, self.assessor):
            build_command(self.settings['cli'][provider_for_model(each['model'])], each['model'], each['effort'], self.out)
        self.recipe = tex_recipe(tex)
        # The authors of the title page; a run keeps the file it was given as <out>/title-page.json.
        self.authors = read_title_page(self.out / 'title-page.json') if (self.out / 'title-page.json').is_file() else []
        # The codes of the subject classification, which the same file gives; none without it.
        self.codes = read_classification(self.out / 'title-page.json') if (self.out / 'title-page.json').is_file() else []
        self.materials = self.plan = self.layout = self.research = None
        self.parts, self.compared, self.open = {}, {}, []
        # What the readings found and the stage `resolve` or the last narrow repair answered with a reason: each
        # with its check, the finding and the reason. It is listed at the end of the run and is not open.
        self.kept = []
        # The end event records the closing pass, including one row per running-text finding.
        # Several findings can quote the same passage.
        self.closed = []
        # Where the manuscript has the elements without a number, as the last check of it found (place): the
        # digest of the text that was checked, and for each element whether and where it was found.
        self.placed = None
        # The stage `resolve` while it is under way: its step, the findings it took up and the answers of its
        # session (resolve). None when it is not under way.
        self.resolving = None
        # The draft that the paper is written from (--from-draft): its statements, formulas and gaps. None otherwise.
        self.sketched = None
        # Whether the title of the paper stays as the first plan of the run has it (produce, `keep_title`). A plan
        # that a later session returns with another title is then sent back (plan_from_draft, resolve_session).
        self.keep_title = False
        # A narrow repair that is under way, with the reading of what it changed: its step, the findings it takes
        # up, and what its later steps need of the earlier ones (narrow_begin). None when none is under way.
        self.narrow = None
        # How often the manuscript was read by itself, and whether a repair that followed a reading beside real
        # papers or a comparison has changed a part since it was last read in that way (read_again).
        self.readings, self.rewritten = 0, False
        # The stages after the writing that were made to their end, each with whether it passed. One that left the
        # manuscript failing did not, and the run ended there (after_writing).
        self.done = {}
        # The collection of real papers and the planning session's account of how the chosen ones are
        # written; --typeset-only has neither.
        self.collection, self.papers, self.study = None, {}, None

    def save(self):
        """state.json: how far the stages after the writing have come, and what the later ones need of the earlier."""
        with self.lock:
            if not self.dry:
                write_json(self.out / 'state.json', {'done': self.done, 'open': self.open, 'readings': self.readings,
                                                     'rewritten': self.rewritten, 'compared': self.compared,
                                                     'narrow': self.narrow, 'kept': self.kept,
                                                     'closed': self.closed, 'resolve': self.resolving,
                                                     'placed': self.placed})

    # -- what a session is given ------------------------------------------------------------------------

    def records(self):
        """root.md, elements.md, elements/ and references.bib, for a session that works from the records."""
        if self.research is None:
            self.research = {**record_files(self.materials), 'references.bib': self.materials['bibliography']}
        return self.research

    def plan_text(self):
        return json.dumps(self.plan, ensure_ascii=False, indent=2) + '\n'

    def section_papers(self, section):
        """The papers the plan names for a section, when there is a collection to take them from."""
        return list(section.get('exemplars') or []) if self.collection is not None else []

    def planning_kit(self):
        """The files of the session that plans: the method, the digest, the record of
        every element, and the whole collection with its list."""
        return {'paper-method.md': method_before_checks(),
                'materials-digest.md': render_digest(self.materials),
                **{name: text for name, text in self.records().items() if name.startswith('elements/')},
                'exemplars.md': render_exemplars(self.collection),
                **{f'exemplars/{key}.tex': text for key, text in self.papers.items()}}

    def kit(self, section):
        """The files of a session that writes or repairs one section: the method, its
        brief, the plan and the records, and, when there is a collection, the account of the chosen papers with
        the papers the plan names for the section."""
        files = {'paper-method.md': method_before_checks(),
                 'brief.md': render_brief(self.materials, self.plan, section, self.layout, self.sketched),
                 'plan.json': self.plan_text(), **self.records()}
        if self.collection is not None:
            files['study.md'] = self.study
            files.update({f'exemplars/{key}.tex': self.papers[key] for key in self.section_papers(section)})
        return files

    def whole_kit(self):
        """What a session that may change every part is given besides the manuscript and its findings, and what its
        prompt says of the papers: the method, the plan and the records, and, when there is
        a collection, the account of the chosen papers with the papers the plan names for the sections (REPAIR_PAPERS)."""
        files = {'paper-method.md': method_before_checks(),
                 'plan.json': self.plan_text(), **self.records()}
        if self.collection is None:
            return files, ''
        papers = {section['id']: self.section_papers(section) for section in self.plan['sections']}
        files['study.md'] = self.study
        files.update({f'exemplars/{key}.tex': self.papers[key] for keys in papers.values() for key in keys})
        return files, REPAIR_PAPERS.format(papers='\n'.join(
            f"  - section `{sid}`, " + ' and '.join(f'`exemplars/{key}.tex`' for key in keys) for sid, keys in papers.items()))

    def research_note(self, section=None):
        """What the prompt says of root.md and of elements/, for the session of one section or of the whole."""
        if section is None:
            return {'root': 'Check conventions against the root in words.', 'elements': ELEMENTS_WHOLE}
        return {'root': ROOT_FIRST if section is self.plan['sections'][0] else ROOT_LATER, 'elements': ELEMENTS_SECTION}

    # -- stages -----------------------------------------------------------------------------------------

    def take_plan(self, plan, study):
        self.plan, self.study = plan, study
        self.layout = Layout(self.materials, plan)

    def keys(self):
        """The keys of the collection, from which a plan chooses its papers."""
        return [entry['key'] for entry in self.collection]

    def make_plan(self, draft):
        """The planning session. For a draft it also requests a list of source searches (PLAN_CITATIONS)."""
        def read(output):
            plan = self.load(output / 'plan.json')
            problems = check_plan(self.materials, plan, self.keys())
            if draft and not isinstance(plan.get('citations'), list):
                problems.append('"citations" is an array of requests to look for sources. Use [] if there are none.')
            # The account is passed on as it is; that it exists and is not empty is all the script checks.
            study = read_file(output / 'study.md') if (output / 'study.md').is_file() else ''
            if not study.strip():
                problems.append('output/study.md is missing or empty. Explain how the selected articles present '
                                'their results and proofs.')
            if problems:
                raise Unusable(problems)
            return plan, study

        # Only the plan of a draft is asked for source searches, and the note on the main result is empty when the
        # declaration that settles the root is the main result.
        next_step = ('As the draft planner, include any requests for source searches in your plan. Other sessions '
                     'use the briefs to sketch the statements and formulas for comparison with the library. '
                     'This run ends with the draft.' if draft else
                     'The briefs go directly to the writers, with no draft stage or source search. '
                     'Once the introduction and abstract are ready, the writers can work on the '
                     'remaining sections in parallel. The command then assembles the manuscript.')
        prompt = (PLAN_OPENING.format(next_step=next_step) + PLAN_KEYS + (PLAN_CITATIONS if draft else '') + plan_accepts()
                  + main_note(self.materials) + PLAN_CLOSING)
        self.take_plan(*self.session('plan', prompt, self.planning_kit(), read,
                                     self.writer, attempts=PLAN_ATTEMPTS))
        self.keep_plan()

    def keep_plan(self, **more):
        """The plan and its account, into <out>, and the event that says what the plan holds."""
        write_text(self.out / 'study.md', self.study)  # the account first: a plan in the folder has its account beside it
        write_json(self.out / 'plan.json', self.plan)
        self.event('plan', statements=len(self.plan['statements']), sections=[s['id'] for s in self.plan['sections']],
                   exemplars=self.plan['exemplars'], papers={s['id']: s['exemplars'] for s in self.plan['sections']},
                   notation=len(self.plan['notation']), **more)

    def plan_from_draft(self, given):
        """The plan of a draft, brought to the materials of this instance; a session repairs it only when it fails.

        The script carries the plan over (carried_plan) and the check of the plan decides. When the check
        finds problems, a planning session receives the plan, what the script changed, the problems, the
        account of the papers and the drafted statements, and returns a plan, within the bound of the
        planning sessions. It is given no paper of the collection: the papers were read for the draft.
        In a run that keeps its title (produce), a plan that the session returns with another title
        than the draft's is sent back with the reason."""
        plan, study, draft = given
        draft = self.sketched or draft  # the draft as the run recorded it when it began, from which its materials were taken
        carried, notes = carried_plan(self.materials, plan, draft)
        problems = check_plan(self.materials, carried, self.keys(), prior=plan)
        self.event('check', check='the plan of the draft, brought to the materials', changes=notes, problems=problems)
        if problems:
            def read(output):
                repaired = self.load(output / 'plan.json')
                found = check_plan(self.materials, repaired, self.keys(), prior=plan)
                if not found and (repaired.get('exemplars') != carried['exemplars']):
                    found.append('Copy "exemplars" from plan.json in the original order. The draft and study.md '
                                 'use that selection.')
                if self.keep_title and repaired.get('title') != carried.get('title'):
                    found.append(TITLE_KEPT)
                if found:
                    raise Unusable(found)
                return repaired

            files = {'paper-method.md': method_before_checks(), 'materials-digest.md': render_digest(self.materials),
                     **{name: text for name, text in self.records().items() if name.startswith('elements/')},
                     'plan.json': json.dumps(carried, ensure_ascii=False, indent=2) + '\n', 'study.md': study,
                     'carried.md': '\n'.join(['# Changes to the draft plan', '',
                                              *(['- ' + note for note in notes] or ['The command made no changes to the draft plan.'])]) + '\n',
                     'problems.md': '\n'.join(['# Problems with the adapted plan', '',
                                               *('- ' + problem for problem in problems)]) + '\n',
                     'draft.json': json.dumps(draft, ensure_ascii=False, indent=2) + '\n'}
            prompt = PLAN_REPAIR_PROMPT.format(plan_keys=plan_revision_instructions(carried, self.materials),
                                               title_rule=(' Keep the title exactly as given in `plan.json`. '
                                                           'The frozen project already uses it.' if self.keep_title else ''))
            carried = self.session('plan', prompt, files, read, self.writer, 'from-draft', attempts=PLAN_ATTEMPTS)
        self.take_plan(carried, study)
        self.sketched = draft
        write_json(self.out / 'draft.json', draft)
        self.keep_plan(from_draft=True, carried=notes, repaired=bool(problems))

    # -- the draft --------------------------------------------------------------------------------------

    def sketch_section(self, section):
        """The sketch of one section: the session that makes it, or the sketch that <out>/sketch already holds."""
        kept = self.out / 'sketch' / (section['id'] + '.json')
        if kept.is_file():
            return read_json(kept)
        sid, elements = section['id'], self.layout.elements
        stated = [item for item in self.plan['statements'] if item['section'] == sid]
        # A formula or an assertion of this section stands in its running text or in a proof that this section writes.
        # A statement that it states and another section proves, as the main theorem can be, has no proof here.
        hosts = {item['label'] for item in self.plan['statements'] if proof_section(self.layout.proof_of(item)) == sid}

        def gap_problems(where, gap, nearest):
            if not isinstance(gap, dict) or not all(is_text(gap.get(key)) for key in ('wanted', 'has', 'reason')):
                return [f'{where}: give "wanted", "has" and "reason" as nonempty strings in the gap object.']
            if nearest and gap.get('element') not in elements:
                return [f'{where}: set "element" in the gap to the name of the closest available result.']
            return []

        def read(output):
            sketch = self.load(output / 'sketch.json')
            problems = []
            statements, formulas, assertions = (sketch.get(key) for key in ('statements', 'formulas', 'assertions'))
            for key, value in (('statements', statements), ('formulas', formulas), ('assertions', assertions)):
                if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
                    raise Unusable([f'output/sketch.json: use an array of objects for "{key}". Use [] if there are no entries.'])
            if [entry.get('label') for entry in statements] != [item['label'] for item in stated]:
                problems.append('In "statements", give one object per numbered statement assigned to this section. '
                                'Use these labels in order: ' + (', '.join(item['label'] for item in stated) or 'none (use [])'))
            for entry in statements:
                where = f"statement {entry.get('label')}"
                if not is_text(entry.get('text')):
                    problems.append(f'{where}: give the complete proposed statement in "text".')
                if entry.get('gap') is not None:
                    problems += gap_problems(where, entry['gap'], False)
            labels = set()
            for entry in formulas:
                label = entry.get('label')
                where = f'formula {label}'
                if not (isinstance(label, str) and LABEL_FORM.fullmatch(label) and label.startswith(f'eq:{sid}-')
                        and label not in labels):
                    problems.append(f'{where}: give the formula a unique "label" beginning with eq:{sid}- '
                                    'followed by lowercase letters, digits and hyphens.')
                labels.add(label)
                if not is_text(entry.get('text')):
                    problems.append(f'{where}: give the formula to display in "text".')
                if entry.get('host') is not None and entry['host'] not in hosts:
                    problems.append(f'{where}: "host" must be null or the label of a numbered statement '
                                    'proved in this section.')
                if (entry.get('element') is None) == (entry.get('gap') is None):
                    problems.append(f'{where}: if an element states the formula, give its name in "element" and set '
                                    '"gap" to null. Otherwise set "element" to null and describe the request in "gap".')
                elif entry.get('element') is not None and entry['element'] not in elements:
                    problems.append(f"{where}: {entry['element']!r} is not in the supplied materials")
                elif entry.get('gap') is not None:
                    problems += gap_problems(where, entry['gap'], True)
            for number, entry in enumerate(assertions, 1):
                where = f'assertion {number}'
                if entry.get('host') is not None and entry['host'] not in hosts:
                    problems.append(f'{where}: "host" must be null or the label of a numbered statement '
                                    'proved in this section.')
                problems += gap_problems(where, entry, True)
            if problems:
                raise Unusable(['output/sketch.json: ' + problem for problem in problems])
            return {'statements': [{'label': e['label'], 'text': e['text'].strip(), 'gap': e.get('gap')} for e in statements],
                    'formulas': [{'label': e['label'], 'host': e.get('host'), 'text': e['text'].strip(),
                                  'element': e.get('element'), 'gap': e.get('gap')} for e in formulas],
                    'assertions': [{key: e.get(key) for key in ('host', 'element', 'wanted', 'has', 'reason')}
                                   for e in assertions]}

        papers = self.section_papers(section)
        first = section is self.plan['sections'][0]
        prompt = SKETCH_PROMPT.format(
            id=sid, title=section['title'], content=section['content'],
            also=' For this introduction, leave out the abstract.' if first else '',
            papers=' and '.join(f'`exemplars/{key}.tex`' for key in papers), **self.research_note(section))
        files = self.kit(section)
        sketch = self.session('sketch', prompt, files, read, self.writer, sid)
        write_json(kept, sketch)
        return sketch

    def compare_sketch(self, section, sketch):
        """The verdicts on the sketched statements of one section, and on its formulas that name an element.

        They come from one comparison session, or from <out>/sketch when the session was already made;
        a section that has nothing to compare has no session."""
        kept = self.out / 'sketch' / (section['id'] + '.compared.json')
        if kept.is_file():
            return read_json(kept)
        elements = self.layout.elements
        states = {item['label']: item['element'] for item in self.plan['statements']}
        rows = [{'label': entry['label'], 'kind': 'numbered statement', 'element': states[entry['label']],
                 'draft_statement': entry['text'], 'declared_gap': entry['gap']} for entry in sketch['statements']]
        rows += [{'label': entry['label'], 'kind': 'displayed formula', 'element': entry['element'],
                  'draft_statement': entry['text'], 'declared_gap': None} for entry in sketch['formulas'] if entry['element']]
        for row in rows:
            element = elements[row['element']]
            row.update(record_statement=element['statement'], lean_statement=lean_form(element))
        verdicts = []
        if rows:
            labels = [row['label'] for row in rows]
            slips = {row['label'] for row in rows if row['declared_gap'] is None}

            def read(output):
                found = self.load(output / 'comparison.json', list)
                if not judged_in_order(found, labels) \
                        or not all(is_text(v.get('text')) for v in found
                                   if v['verdict'] == 'differs' and v['label'] in slips and v.get('partial') is not True):
                    raise Unusable(['output/comparison.json needs one object per entry in statements.json, in order. '
                                    'Include its "label" and a "verdict" of "same" or "differs". For "differs", '
                                    'explain the "difference". Supply the corrected "text" unless the sketch '
                                    'declares a gap or the difference is a partial match.'])
                return [{'label': v['label'], 'verdict': v['verdict'], 'difference': v.get('difference') or '',
                         'text': v['text'].strip() if is_text(v.get('text')) else '',
                         'partial': v['verdict'] == 'differs' and v['label'] in slips and v.get('partial') is True,
                         'record_disagreement': v['record_disagreement'] if is_text(v.get('record_disagreement')) else ''}
                        for v in found]

            files = {'paper-method.md': method_sections('When one element can replace another',
                                                        'Matching a numbered statement to its declaration',
                                                        'Drafting the statements and formulas'),
                     'plan.json': json.dumps({'notation': self.plan['notation']}, ensure_ascii=False, indent=2) + '\n',
                     'statements.json': json.dumps(rows, ensure_ascii=False, indent=2) + '\n',
                     'records.md': render_records(self.materials, {row['element'] for row in rows}, self.layout),
                     **{name: text for name, text in self.records().items() if name.startswith('elements')}}
            verdicts = self.session('compare', DRAFT_COMPARE_PROMPT.format(title=section['title']), files, read,
                                    self.assessor, section['id'],
                                    check={None: 'the comparison of the drafted statements and formulas of the section "'
                                                 + collapsed(section['title']) + '" with their elements'})
            if verdicts is None:
                # Not made (session): the sketch stands as it was sketched, and the comparisons after the draft and
                # of the paper are the ones that judge these texts.
                return []
        write_json(kept, verdicts)
        return verdicts

    def draft(self):
        """The draft of the paper, from the plan: draft.json in <out>, and the end of the run; returns the exit code.

        For each section a session sketches the statements, the formulas that are used as results and
        the gaps, the sections side by side. Sessions then compare what was sketched with the elements.
        A statement or a formula that differs from its element is a gap the sketch declared, which
        stays, or a slip, which is replaced by the text the comparison gives. One slip is not replaced:
        a text that states only some of the parts of its element stays, as a gap that a declaration of
        those parts closes (PARTIAL). A gap that the comparison finds to be none is dropped. Every
        sketch and every list of verdicts is kept in <out>/sketch when it is accepted, so a run that
        was stopped does not make it again."""
        sections = self.plan['sections']
        (self.out / 'sketch').mkdir(exist_ok=True)
        sketches = self.side_by_side([lambda section=section: self.sketch_section(section) for section in sections])
        compared = self.side_by_side([lambda section=section, sketch=sketch: self.compare_sketch(section, sketch)
                                      for section, sketch in zip(sections, sketches)])
        states = {item['label']: item['element'] for item in self.plan['statements']}
        draft = {'statements': [], 'formulas': [], 'gaps': [],
                 'citations': [{key: entry.get(key) for key in ('element', 'result', 'reason')}
                               for entry in self.plan.get('citations', [])],
                 # The draft records the main result it was made around when that is not the settling declaration,
                 # so that the paper is written from it around the same theorem.
                 **({'main': self.materials['main']} if 'settles' in self.materials else {})}
        slips, dropped, disagreements, trimmed = [], [], [], []

        def gap(kind, section, label, host, element, said):
            draft['gaps'].append({'id': f"g{len(draft['gaps']) + 1}", 'kind': kind, 'section': section, 'label': label,
                                  'host': host, 'element': element, 'wanted': said['wanted'], 'has': said['has'],
                                  'reason': said['reason'], 'closed_by': None})
            return draft['gaps'][-1]['id']

        for section, sketch, verdicts in zip(sections, sketches, compared):
            sid, judged = section['id'], {verdict['label']: verdict for verdict in verdicts}
            disagreements += [{'label': label, 'record_disagreement': verdict['record_disagreement']}
                              for label, verdict in judged.items() if verdict['record_disagreement']]
            for kind, entries in (('statement', sketch['statements']), ('formula', sketch['formulas'])):
                for entry in entries:
                    verdict, text, said = judged.get(entry['label']), entry['text'], entry['gap']
                    if verdict and verdict['verdict'] == 'differs' and said is None and verdict['partial']:
                        # The text states some of the parts of its element and nothing else. It stays, as a gap
                        # that a declaration of those parts alone closes.
                        said = {'element': entry.get('element'), 'wanted': text, 'has': verdict['difference'],
                                'reason': PARTIAL}
                        trimmed.append(entry['label'])
                    elif verdict and verdict['verdict'] == 'differs' and said is None:
                        slips.append({'label': entry['label'], 'difference': verdict['difference']})
                        text = verdict['text']
                    elif verdict and verdict['verdict'] == 'same' and said is not None:
                        dropped.append(entry['label'])
                        said = None
                    if kind == 'statement':
                        element = states[entry['label']]
                        draft['statements'].append({
                            'label': entry['label'], 'section': sid, 'element': element, 'text': text,
                            'gap': gap('statement', sid, entry['label'], None, element, said) if said else None})
                    else:
                        draft['formulas'].append({
                            'label': entry['label'], 'section': sid, 'host': entry['host'], 'text': text,
                            'element': entry['element'],
                            'gap': gap('formula', sid, entry['label'], entry['host'], said['element'], said) if said else None})
            for entry in sketch['assertions']:
                gap('assertion', sid, None, entry['host'], entry['element'], entry)
        write_json(self.out / 'draft.json', draft)
        self.event('draft', statements=len(draft['statements']), formulas=len(draft['formulas']),
                   gaps=[{key: entry[key] for key in ('id', 'kind', 'section', 'label', 'element')} for entry in draft['gaps']],
                   citations=[entry['element'] for entry in draft['citations']], slips=slips, gaps_dropped=dropped,
                   partial=trimmed, record_disagreements=disagreements)
        self.event('end', status='draft', open=[], kept=[], **({'not_done': list(self.undone)} if self.undone else {}))
        # As in Paper.finish: the folder and the name of an element are printed with depmap.say.
        depmap.say(f'The draft is in {self.out / "draft.json"}. See plan.json and study.md in the same folder. '
                   f'The log is in {self.out / "log.json"}.')
        for line in not_done_lines(self.undone):
            depmap.say(line)
        print(f"The draft contains {counted(len(draft['statements']), 'statement')}, {counted(len(draft['formulas']), 'formula')}, "
              f"{counted(len(draft['gaps']), 'gap')} and {counted(len(draft['citations']), 'request')} to look for sources.")
        return 0

    def written(self, section):
        """Whether a section is written; the introduction is written with the abstract."""
        return section['id'] in self.parts and (section is not self.plan['sections'][0] or 'abstract' in self.parts)

    def write_parts(self):
        """The sections that are not written yet: the introduction first and alone, the others side by side.

        The introduction defines the objects of the problem and states the main result, so every other
        writer is given it. The other sections rest on the plan alone and are written in any order."""
        sections = self.plan['sections']
        todo = [section for section in sections if not self.written(section)]
        if todo and todo[0] is sections[0]:
            self.write_section(todo.pop(0))
        self.side_by_side([lambda section=section: self.write_section(section) for section in todo])

    def write_section(self, section):
        sections = self.plan['sections']
        first = section is sections[0]
        names = [section['id']] + (['abstract'] if first else [])

        def read(output):
            written = written_parts(output, names)
            missing = [f'output/{name}.tex was not written or is empty' for name in names if name not in written]
            if missing:
                raise Unusable(missing)
            return written

        with self.lock:  # the parts that are finished now; a part that is finished later is not seen by this session
            finished = {other['id']: self.parts[other['id']] for other in sections if self.written(other)}
            if finished and 'abstract' in self.parts:
                finished['abstract'] = self.parts['abstract']
        held = [f"`parts/{other['id']}.tex`"
                + (' with `parts/abstract.tex` (the introduction and the abstract)' if other is sections[0]
                   else f" (Section {number}, \"{other['title'].strip()}\")")
                for number, other in enumerate(sections, 1) if other['id'] in finished]
        others = any(other['id'] not in finished and other is not section for other in sections)
        papers = self.section_papers(section)
        prompt = WRITE_PROMPT.format(
            id=section['id'], title=section['title'], content=section['content'],
            also=' and the abstract' if first else '',
            order=(ORDER_AGAIN if finished else ORDER_FIRST) if first else ORDER_LATER, **self.research_note(section),
            drafted=DRAFTED if self.sketched and drafted_lines(self.plan, section, self.sketched) else '',
            parts=PARTS.format(held=', '.join(held), others=PARTS_OTHERS if others else '') if finished else NO_PARTS,
            papers=' and '.join(f'`exemplars/{key}.tex`' for key in papers),
            abstract=(' Put the abstract in `output/abstract.tex` without the abstract '
                      'environment.') if first else '')
        files = {**self.kit(section), **{f'parts/{name}.tex': text for name, text in finished.items()}}
        self.keep(self.session('write', prompt, files, read, self.writer, section['id']))

    def keep(self, parts):
        """Take the new text of parts, in memory and in <out>/parts; the abstract before the introduction it came with."""
        with self.lock:
            for name in sorted(parts, key=lambda name: name != 'abstract'):
                (self.out / 'parts').mkdir(exist_ok=True)
                write_text(self.out / 'parts' / (name + '.tex'), parts[name])
                self.parts[name] = parts[name]

    def comparison_context(self):
        """A convention anywhere in the manuscript can change a statement's meaning.
        Each reader can also consult every element record, including definitions."""
        return sha256_text(json.dumps([self.parts, self.plan, self.materials['elements']], sort_keys=True))

    def assemble(self):
        """paper.tex, references.bib and the correspondence file from the parts as they stand."""
        tex, spans = assemble(self.plan, self.parts, self.authors, self.codes)
        bibliography = capitals_kept(self.materials['bibliography'])
        inputs = ((self.out / 'paper.tex', tex), (self.out / 'references.bib', bibliography))
        if (self.out / 'paper.pdf').is_file():
            inputs = [(path, content) for path, content in inputs
                      if not path.is_file() or path.read_bytes() != content.encode('utf-8')]
            if inputs:
                remove_pdf(self.out)
        for path, content in inputs:
            write_text(path, content)
        elements = {e['name']: e for e in self.materials['elements']}
        by_label = {item['label']: item for item in self.plan['statements']}
        rows, instances = [], self.instances()
        context = self.comparison_context()
        for found in found_statements(self.plan, self.parts):
            if found['label'] not in by_label:
                continue  # the machine check reports it
            element = elements[by_label[found['label']]['element']]
            digest = sha256_text(found['text'])
            judged = self.compared.get(found['label'])
            # This field records the planned citation. It gives no verdict on the library proof.
            cited = element['source'] if self.layout.proof_of(by_label[found['label']]) == 'cited' else None
            # A statement for which the draft proposed a proof from a cited general theorem, by a specialisation,
            # names that theorem. The writer checks the proposal against the record and can prove the statement
            # otherwise, so the row also says whether the part that holds the proof cites the work. A key that
            # is cited there can stand for another use of the work.
            instance = next((entry for entry in instances if entry['label'] == found['label']), None)
            rows.append({'number': f"{found['kind'].capitalize()} {found['number']}", 'label': found['label'],
                         'element': element['name'], 'states': element['states'] or element['name'], 'cited': cited,
                         **({'instance_of': {'key': instance['key'], 'where': instance['where'],
                                             'key_cited': instance['key'] in cited_keys(
                                                 uncommented(self.parts[instance['proof']]))}} if instance else {}),
                         'record_statement': element['statement'], 'record_statement_from': element['statement_from'],
                         'lean_statement': lean_form(element), 'paper_statement': found['text'],
                         'paper_statement_sha256': digest, 'comparison_context_sha256': context,
                         'comparison': ({'verdict': judged['verdict'], 'difference': judged['difference'],
                                         'record_disagreement': judged['record_disagreement']}
                                        if judged and judged['context'] == context else {'verdict': 'not compared'})})
        # A comparison that was not made (session) is recorded for a statement as long as its present text has no
        # verdict; the row then says why it has none.
        pending = {row['label']: row for row in rows if row['comparison']['verdict'] == 'not compared'}
        with self.lock:
            kept = [entry for entry in self.undone
                    if entry['kind'] != 'compare' or entry['about'] is None
                    or (entry['about'] in pending
                        and entry.get('version') == context)]
            if kept != self.undone:
                self.undone = kept
                if not self.dry:
                    write_json(self.out / 'not-done.json', self.undone)
            stopped = {entry['about']: entry for entry in self.undone if entry['kind'] == 'compare'}
        for row in rows:
            if row['label'] in stopped and row['label'] in pending:
                row['comparison']['not_done'] = not_done_lines([stopped[row['label']]])[0]
        # An element without a number carries, under "in_text", what the check of the manuscript found of it
        # (place), as long as the manuscript is the text that was checked.
        found = (self.placed or {}).get('found') if (self.placed or {}).get('digest') == self.text_digest() else None
        write_json(self.out / 'correspondence.json', {
            'root': self.materials['root']['name'], 'main_result': self.materials['main'],
            **({'settled_by': self.materials['settles']} if 'settles' in self.materials else {}),
            'revision': self.materials['revision'], 'statements': rows,
            'others': [{**item, **({'in_text': found[item['element']]} if found and item['element'] in found else {})}
                       for item in self.plan['others']],
            # The elements that the paper takes from a cited general theorem by a specialisation, numbered or not.
            # This list comes from the draft. It does not establish that the specialisation is correct.
            'instances': [{key: entry[key] for key in ('element', 'key', 'where')}
                          for entry in (self.sketched or {}).get('instances') or []
                          if entry['key'] in self.materials['bibliography_keys'] and entry['element'] in elements],
            # Only current notices remain here. See the "not done" events in log.json for earlier skips.
            'not_done': not_done_lines(self.undone)})
        return tex, spans, rows

    def hold_parts(self):
        """Keep the parts as they stand as files in <out>/typeset/parts, from which `settle` can put them back."""
        store = self.out / 'typeset' / 'parts'
        shutil.rmtree(store, ignore_errors=True)
        store.mkdir(parents=True, exist_ok=True)
        for name, text in self.parts.items():
            write_text(store / (name + '.tex'), text)

    def checked(self):
        """Assemble the manuscript, check it by machine and typeset it, once; what fails, with the manuscript.

        Returns the kind of repair that takes up what fails ('machine', 'typeset' or 'wide'), the
        problems, the part that each concerns or None, paper.tex and the lines of its parts. The
        typesetting is made only for a manuscript that passes the machine checks, and the lines are
        measured only in one that was typeset. What these checks left open before is replaced."""
        tex, spans, _ = self.assemble()
        if self.recipe:
            remove_pdf(self.out)  # assemble already removes a PDF whose inputs changed
        found = machine_findings(self.materials, self.plan, self.parts)
        kind, problems, where = 'machine', [item['problem'] for item in found], [item['part'] for item in found]
        self.event('check', check=MACHINE, problems=problems)
        if not problems and self.recipe:
            folder = self.out / 'typeset'
            folder.mkdir(exist_ok=True)
            for name in ('paper.tex', 'references.bib'):
                shutil.copyfile(self.out / name, folder / name)
            # TeX stops at its first error and names the line at which it noticed it, which can lie after the
            # part that caused it. So an error of the typesetting goes to the session that may change every part.
            kind, problems = 'typeset', typeset(folder, self.recipe)
            where = [None] * len(problems)
            self.event('check', check=TYPESETTING, command=self.recipe[0], problems=problems)
            if not problems:
                shutil.copyfile(folder / 'paper.pdf', self.out / 'paper.pdf')
                kind, problems = 'wide', wide_lines(folder / 'paper.log') + tight_displays(folder, self.recipe)
                where = [part_at(spans, int(line[1])) if (line := WIDE_LINE.match(problem)) else None
                         for problem in problems]
                self.event('check', check=WIDE, problems=problems)
        replaced = (MACHINE, TYPESETTING, WIDE) if self.recipe else (MACHINE, TYPESETTING)
        self.open = [item for item in self.open if item['check'] not in replaced]
        if not self.recipe:
            prefix = 'Earlier measurement, not rechecked in this pass. '
            for item in self.open:
                if item['check'] == WIDE:
                    item['problems'] = [prefix + p.removeprefix(prefix) for p in item['problems']]
        return kind, problems, where, tex, spans

    def settle(self, rounds=REPAIR_ROUNDS):
        """Assemble, check by machine and typeset, with repair sessions for what fails; True when nothing fails.

        `rounds` is the number of repairs at the most. With 0 the manuscript is assembled, checked and
        typeset once, and what fails is reported and not repaired. A repair session can leave every
        part as it is and say why (repair_session). When no session changes a part, repairs stop
        and each assigned problem is reported with the reason its session gave.

        Parts that passed these checks can be held as files in <out>/typeset/parts, so that they can
        be put back: the parts as they were typeset before a repair of lines that are too wide, which
        this method holds, and the parts as they stood before a repair of what a reading or a
        comparison found, which that repair holds (repaired). When the repairs end with the manuscript
        failing and such parts are held, they are put back, and the manuscript is checked and typeset
        once more, without a repair. A line that is too wide stops nothing, and neither does its
        repair: after it the paper carries the wide lines. The files stay until the settling ends, so
        that a run that was stopped in between and is continued can still put the parts back."""
        # `held`: the parts that are put back when the repairs end with the manuscript failing. `store` holds the
        # same texts as files for as long as they can be put back. A settling that makes no repair puts nothing
        # back, so it reads none.
        store = self.out / 'typeset' / 'parts'
        repairs, held = 0, (written_parts(store, self.parts) or None) if rounds else None
        kind, problems, where, tex, spans = self.checked()
        while problems:
            if kind == 'wide':
                # A wide line that lies in no part stands in what the script supplied: a title or a heading of the
                # plan, the author lines, the bibliography. A repair changes the parts and keeps all of these, so
                # such a line goes to no session and is reported with the lines that the repairs leave.
                given = [(number, problem, part) for number, (problem, part) in enumerate(zip(problems, where))
                         if part is not None]
                if not given or repairs == rounds:
                    break
                held = dict(self.parts)
                self.hold_parts()  # before the repair changes a part, so that a run that is stopped after it finds them
            elif repairs < rounds:
                given = [(number, problem, part) for number, (problem, part) in enumerate(zip(problems, where))]
            elif held is not None:
                # The manuscript fails, and no repair is left for it. The parts that are held passed these checks,
                # so they are put back, and the manuscript is checked and typeset once more, without a repair.
                back = {name: text for name, text in held.items() if text != self.parts[name]}
                self.event('repair undone', parts=sorted(back),
                           check=TYPESETTING if kind == 'typeset' else MACHINE, problems=problems)
                self.keep(back)
                shutil.rmtree(store, ignore_errors=True)
                held, rounds = None, repairs
                kind, problems, where, tex, spans = self.checked()
                continue
            else:
                break
            report = self.repair(kind, [problem for _, problem, _ in given], [part for _, _, part in given], tex, spans)
            repairs += 1
            if report['changed']:
                kind, problems, where, tex, spans = self.checked()
                continue
            # Every session kept its parts, so the manuscript is the one that was checked and a further repair
            # would be given the same problems. Each is reported with the reason its session gave, found by the
            # number of its finding and not by its text: two problems can have the same text, as two copies of one
            # TeX error do. A wide line that went to no session is reported without a reason.
            reasons = {given[answer['finding'] - 1][0]: answer['note'] for answer in report['response']}
            problems = [f'{problem} ({KEPT_PARTS}{reasons[number]})' if number in reasons else problem
                        for number, problem in enumerate(problems)]
            rounds = repairs
        shutil.rmtree(store, ignore_errors=True)  # the settling ends here, and nothing is left to put back
        if problems and kind != 'wide':
            self.open.append({'check': TYPESETTING if kind == 'typeset' else MACHINE, 'after_repairs': repairs,
                              'problems': problems})
            self.save()
            return False
        if problems:
            # The paper is typeset. A line that still stands out into the margin is reported and stops nothing.
            self.open.append({'check': WIDE, 'after_repairs': repairs, 'problems': problems})
        self.save()
        return True

    def repair(self, kind, findings, where, tex=None, spans=None, narrow=False, numbers=None):
        """Sessions that change the parts for what a check or a reader found; returns what the log has of the repair.

        `where` names for each finding the part it concerns, or None. The findings of one section go to a
        session for that section, which has the section's brief and changes that section only, and
        these sessions run side by side; the abstract goes with the introduction. What concerns no
        single section goes to one session that may change every part, after the others, on the
        manuscript as they left it. After a reading that session is always launched: it is the one that
        compares what the reader understood with the research.

        A narrow repair is the last one its findings receive: its sessions are told to change the
        passages their findings name and nothing else, the session for the whole is launched only for
        findings that concern no single section, and what they change does not count as a rewriting of
        the manuscript, because narrow_run has every changed passage read. `numbers` are then the
        numbers under which the log knows the findings; without it they are counted from 1."""
        if tex is None:
            tex, spans, _ = self.assemble()
        sections = self.plan['sections']
        items = findings['findings'] if kind == 'reading' else findings
        home = part_homes(self.plan)
        where = [home.get(part) for part in where]
        groups = [(section, [n for n, sid in enumerate(where) if sid == section['id']]) for section in sections]
        groups = [(section, numbers) for section, numbers in groups if numbers]
        rest = [n for n, sid in enumerate(where) if sid is None]

        def one(section, places, tex, spans):
            return self.repair_session(kind, section, [items[n] for n in places], findings, tex, spans, narrow)

        number = lambda n: numbers[n] if numbers else n + 1
        results = self.side_by_side([lambda section=section, places=places: one(section, places, tex, spans)
                                     for section, places in groups])
        if kind == 'reading' and not narrow:
            # Section editors may trace a problem to another part. The whole-paper
            # editor sees their reasons without taking on duplicate response items.
            notes = [{'section': section['id'], 'reported': items[n], 'note': answer['note']}
                     for (section, positions), (_, answers) in zip(groups, results)
                     for n, answer in zip(positions, answers) if answer['action'] == 'kept']
            if notes:
                findings = {**findings, 'section_notes': notes}
        if rest or (kind == 'reading' and not narrow):
            if any(changed for changed, _ in results):
                tex, spans, _ = self.assemble()
            results.append(one(None, rest, tex, spans))
            groups.append((None, rest))
        changed = sorted({name for names, _ in results for name in names})
        # Use the order and numbers of the findings passed to repair. For wide lines these exclude
        # unassigned problems. A LaTeX repair that changed a part gave no answers (repair_session).
        answers = {n: {**answer, 'finding': number(n)} for (_, places), (_, answered) in zip(groups, results)
                   for n, answer in zip(places, answered or [])}
        report = {'changed': changed, 'response': [answers[n] for n in sorted(answers)],
                  'sessions': [{'section': section['id'] if section else None, 'findings': [number(n) for n in places],
                                'changed': names} for (section, places), (names, _) in zip(groups, results)]}
        self.event('repair', of=kind, **({'narrow': True} if narrow else {}), **report)
        return report

    def repaired(self, kind, findings, where):
        """A repair of what a reading or a comparison found, with the settling of the manuscript that it leaves.

        Returns what the log has of the repair (repair), or None when the manuscript is left failing.
        The parts are saved before the repair (hold_parts). A later repair of wide lines can
        replace that saved copy. Report "undone" only when a rollback restores the
        text that was read or compared. A repair that changes no part leaves the manuscript with
        its previous checks, including any wide lines."""
        before, rewritten = dict(self.parts), self.rewritten
        self.hold_parts()
        report = self.repair(kind, findings, where)
        if not report['changed']:
            shutil.rmtree(self.out / 'typeset' / 'parts', ignore_errors=True)
            return report
        logged = len(self.log)
        if not self.settle():
            return None
        undone = next((event for event in self.log[logged:] if event['event'] == 'repair undone'), None)
        if undone and self.parts == before:
            # The manuscript is the text from before the repair, so it is rewritten no more than it was then.
            self.rewritten = rewritten
            self.save()
            report['undone'] = FAILING + ' '.join(undone['problems'])
        return report

    def repair_session(self, kind, section, items, report, tex, spans, narrow):
        """One repair session, for one section or, without `section`, for the whole; the parts it changed and its answers.

        A session that takes up what a reading or a comparison found answers each finding: revised, or
        kept and why. One that reports a revision and returns no changed part is sent back. A session
        that repairs the LaTeX (machine checks, typesetting, wide lines) returns its changed parts and
        no answers. It can also leave every part as it is, as when the cause of a problem lies in what
        the command supplies: it then answers each finding with the reason, and is accepted with
        these reasons, which `settle` reports with the problems. Without a changed part and without
        the reasons its output is sent back."""
        sections = self.plan['sections']
        first = section is sections[0]
        names = list(self.parts) if section is None else [section['id']] + (['abstract'] if first else [])
        answers = kind in NARROW_KINDS.values()  # the kinds whose session answers each finding: revised, or kept and why
        # Coverage accepts the same response format throughout. Offer a move only for a mathematical derivation.
        actions = ('revised', 'moved', 'kept') if kind == 'coverage' else ('revised', 'kept')
        can_move = kind == 'coverage' and any('source' not in item for item in items)
        told_response = RESPONSE_MOVED if can_move else RESPONSE if answers else RESPONSE_UNCHANGED

        def read(output):
            changed = {name: text for name, text in written_parts(output, names).items() if text != self.parts[name]}
            if not answers:
                if changed:
                    return changed, None
                try:
                    response = self.load(output / 'response.json', list)
                except Unusable:
                    response = []
                if not answered_each(response, len(items), ('kept',)):
                    raise Unusable(['In the previous submission no part was changed and `output/response.json` '
                                    f'did not match the required format (expected {counted(len(items), "response")}).'])
                return changed, response
            response = self.load(output / 'response.json', list)
            if not answered_each(response, len(items), actions):
                advice = (' Use "moved" only for a mathematical derivation transferred intact into the '
                          'proof that uses it.' if can_move else '')
                raise Unusable([f'In output/response.json, give one object per assigned finding in order '
                                f'(expected {len(items)}). Number "finding" from 1 in this assignment. '
                                'Include a nonempty "note". Use "revised" for a '
                                'correction or "kept" if you left the passage unchanged.' + advice])
            faults = [fault for item, r in zip(items, response) if r['action'] == 'moved'
                      for fault in self.move_faults(item, {**self.parts, **changed}, spans)]
            if faults:
                raise Unusable(faults)
            # A move is a change like every other from here on: it is settled and read with the others.
            response = [{**r, 'action': 'revised', 'moved': True} if r['action'] == 'moved' else r for r in response]
            if not changed and any(r['action'] == 'revised' for r in response):
                raise Unusable(['The earlier response reported a revision, but no part was changed. '
                                'Write each revised part in full to `output/<name>.tex` using its name in `parts/`. '
                                'If you make no change for a finding, mark it "kept" in '
                                '`output/response.json` and explain why in "note".'])
            return changed, response

        found = {'understanding': report['understanding'], 'findings': items} if kind == 'reading' else items
        if kind == 'reading' and section is None and not narrow and 'section_notes' in report:
            found['section_notes'] = report['section_notes']
        given = {'paper.tex': tex, 'findings.json': json.dumps(found, ensure_ascii=False, indent=2) + '\n',
                 **{f'parts/{name}.tex': self.parts[name] for name in names}}
        if kind == 'coverage' and any('source' in item for item in items):
            # Give the repairer the same source evidence the comparison received.
            given['attributions.json'] = json.dumps((self.sketched or {}).get('attributions') or [],
                                                    ensure_ascii=False, indent=2) + '\n'
        lines = part_spans(spans, names)
        told = ((NARROW_WHOLE_KINDS if section is None else NARROW_SECTION_KINDS)[kind]
                + (NARROW_AGAIN if any('open_because' in item for item in items) else '')) if narrow \
            else (WHOLE_KINDS if section is None else SECTION_KINDS)[kind]
        if kind == 'coverage':
            guidance = []
            if any('source' not in item for item in items):
                if any(item.get('section') == 'abstract' and 'source' not in item for item in items):
                    guidance.append(COVERED_ABSTRACT)
                guidance.append(COVERED_DECIDE)
            if 'attributions.json' in given:
                guidance.append(COVERED_ATTRIBUTION)
            told = told.format(guidance='\n\n'.join(guidance))
        if section is None:
            files, papers = self.whole_kit()
            files.update(given)
            prompt = REPAIR_PROMPT.format(kind=told, response=told_response, spans=lines,
                                          papers=papers, **self.research_note())
        else:
            papers = self.section_papers(section)
            files = {**self.kit(section), **given}
            prompt = SECTION_REPAIR_PROMPT.format(
                id=section['id'], title=section['title'], kind=told, response=told_response,
                also=' This assignment includes the abstract.' if first else '',
                spans=lines, held=' and '.join(f'`parts/{name}.tex`' for name in names),
                outputs=' and '.join(f'`output/{name}.tex`' for name in names),
                papers=SECTION_PAPERS_FILES.format(papers=' and '.join(
                    f'`exemplars/{key}.tex`' for key in papers)) if self.collection is not None else '',
                **self.research_note(section))
        changed, response = self.session('repair', prompt, files, read, self.writer,
                                         ('narrow-' if narrow else '') + (kind if section is None else f"{kind}-{section['id']}"))
        with self.lock:
            if changed and kind in ('likeness', 'comparison') and not narrow:
                # Recorded before the parts are replaced, so that a run stopped just here still reads what was rewritten.
                self.rewritten = True
                self.save()
            if changed and kind in ('machine', 'typeset', 'wide') and any(e['event'] == 'closing' for e in self.log):
                # Another editor may fail before repair() can log the whole group.
                due = set(changed)
                if any(REF.findall(uncommented(text)) != REF.findall(uncommented(self.parts[name]))
                       for name, text in changed.items()):
                    due.update(self.new_displays(running_text(self.plan, self.parts, spans),
                                                 running_text(self.plan, {**self.parts, **changed}, spans)))
                self.event('coverage due', changed=sorted(due))
            self.keep(changed)
        return sorted(changed), response

    def move_faults(self, finding, parts, spans):
        """Why a repair session's move of a passage is not accepted, as sentences for the next session; none when it is.

        `finding` is a finding about the running text whose passage the session says it moved into
        the proof that uses it, and `parts` are the parts as the session left them. A move changes
        where a passage stands and not what it says, so the passage that the finding quotes has to
        stand inside a proof, word for word, and no longer in the text that is compared with the
        elements (running_text). A formula of the passage that carries a label has to stand before
        every reference to it, since a derivation can be moved behind a place that uses it."""
        quote, faults = collapsed(finding['quote']), []
        inside = collapsed(' '.join(proof[0] for text in parts.values()
                                    for proof in PROOF_ENVIRONMENT.finditer(uncommented(text))))
        compared = collapsed(' '.join(entry['text'] for entries in running_text(self.plan, parts, spans).values()
                                      for entry in entries))
        said = shortened(quote, 160)
        if quote not in inside:
            faults.append(f'You marked "{said}" as "moved", but it does not appear unchanged inside a proof. '
                          'Move the passage intact or use "revised" if you reworded it.')
        if quote in compared:
            faults.append(f'You marked "{said}" as "moved", but the text still appears outside a proof '
                          'or an outside reference still points to its formula.')
        order = ['abstract'] + [section['id'] for section in self.plan['sections']]
        whole = '\n'.join(uncommented(parts[name]) for name in order)
        for label in LABEL.findall(finding['quote']):
            at = whole.find('\\label{' + label + '}')
            early = [match for match in REF.finditer(whole) if label in [target.strip() for target in match[1].split(',')]
                     and match.start() < at]
            if at >= 0 and early:
                faults.append(f'The first reference to \\label{{{label}}} now precedes the formula. '
                              'Put the derivation before its first use.')
        if 'source' in finding:
            return [f'The finding about "{said}" concerns an attribution. Moving the passage cannot correct it. '
                    'Check the attribution against attributions.json. Use "revised" if you corrected or removed '
                    'it, or "kept" if you left it unchanged. Explain your decision in "note".']
        return faults

    def read_and_repair(self):
        """Independent readings of the manuscript; a repair of what the reader found follows each of them.

        The repair after every reading but the last may rewrite, and the next reading reads what it
        left. The repair after the last reading is narrow, and a session reads the passages it changed
        (narrow_run). A skipped reading can leave an edit without a judgment. A completed reading
        speaks for the manuscript as it then stands, so it replaces what an earlier
        reading left open. A repair after which the manuscript still fails is put back (repaired): the
        readings end there, and what the reader found stays open with that reason. A run that was
        stopped inside the narrow repair or the reading of its changes is continued there, and its
        readings are not made again."""
        if self.narrowing(READING):
            return self.narrow_finish() and self.read_through()
        reader = method_part(READER_SECTION)

        def read(output):
            report = self.load(output / 'reading.json')
            findings = report.get('findings')
            if not report.get('understanding') or not isinstance(findings, list) \
                    or not all(isinstance(f, dict) and is_text(f.get('where')) and is_text(f.get('problem')) for f in findings):
                raise Unusable(['output/reading.json needs "understanding" and a "findings" array. '
                                'Give a location in "where" and describe the "problem" for each finding.'])
            return report

        for number in range(1, READING_ROUNDS + 1):
            self.readings += 1  # counted over the whole run, so the log tells the later readings from the first ones
            self.save()
            files = {'paper.tex': read_file(self.out / 'paper.tex'), 'references.bib': self.materials['bibliography']}
            report = self.session('read', READ_PROMPT.format(reader=reader), files, read, self.assessor,
                                  check={None: 'the independent reading of the manuscript with its bibliography and intended readership'})
            if report is None:
                # The reading was not made (session). The same manuscript would be given to the next one, so the
                # readings end here, and what an earlier reading left open stays as it is.
                break
            self.event('reading', round=self.readings, understanding=report['understanding'], findings=report['findings'])
            self.open = [item for item in self.open if item['check'] != READING]
            if not report['findings']:
                break
            if number == READING_ROUNDS:
                # What the last reading found is open until the narrow repair and the reading of its changes are done.
                self.open.append({'check': READING, 'after_repairs': READING_ROUNDS - 1, 'problems': report['findings']})
                self.narrow_begin(READING, understanding=report['understanding'])
                if not self.narrow_finish():
                    return False
                break
            repair = self.repaired('reading', {'understanding': report['understanding'], 'findings': report['findings']},
                                   [named_part(self.plan, finding.get('section')) for finding in report['findings']])
            if repair is None:
                return False
            pending = []
            for finding, answer in zip(report['findings'], repair['response']):
                action = 'kept the text' if answer['action'] == 'kept' else 'reported a revision'
                reason = (repair['undone'] if 'undone' in repair and answer['action'] == 'revised' else
                          f"The editor {action}. {answer['note']} "
                          "No later completed reading has assessed the result.")
                pending.append({**finding, 'open_because': reason})
            self.open.append({'check': READING, 'after_repairs': number, 'problems': pending})
            self.save()
            if 'undone' in repair:
                # The manuscript is the text that was read. The same text would be given to the next reader, so
                # the readings end here, and what this one found stays open with the reasons above.
                break
        return self.read_through()

    def read_through(self):
        """End this series even when a check was skipped. A later rewrite can trigger a new series."""
        self.rewritten = False
        self.save()
        return True

    def read_again(self):
        """The readings of the manuscript by itself, made again when a repair has rewritten it since.

        A repair that follows a reading beside real papers rewrites passages for their manner, and one
        that follows a comparison corrects a statement and adjusts its proof. Either can change what a
        proof says or take out a step that the reader needs. The machine checks do not see that, and the
        comparison sees only the numbered statements. So whenever such a repair changed a part, a reader
        who has nothing but the manuscript reads what it left, in the same way and within the same bound
        as before. When none did, the manuscript is as its last reading left it and is not read again.
        False only when the manuscript is left failing (repaired)."""
        return not self.rewritten or self.read_and_repair()

    def read_beside_papers(self):
        """Readings of the manuscript beside papers the plan did not choose, each with the next ones of their list.

        They go on until LIKENESS_CLEAN readings in succession find no departure, and there are at most
        LIKENESS_ROUNDS. When the papers of the list are used up, the readings take them again from the
        first. A reading with departures is followed by a repair. After the last reading that the bound
        allows, the repair is narrow and a session reads the passages it changed (narrow_run); what it
        kept, what was undone, or what a sound change did not answer stays open. When the last reading found nothing and the one before it
        had departures, those were repaired and one reading has confirmed the repair where two are asked
        for, so they stay open with that reason. The comparison is made in either case, after read_again
        when a repair that may rewrite changed a part. A repair after which the manuscript still fails
        is put back (repaired), and the next reading reads the text as it was; where the series then
        ends with those departures open, their reason says so. False only when the manuscript is left
        failing. A run that was stopped inside the narrow repair or the reading of its changes is
        continued there."""
        if self.narrowing(LIKENESS):
            return self.narrow_finish()
        section = method_part(LIKENESS_SECTION)
        order = likeness_papers(self.collection, self.plan['exemplars'])
        # These readings speak for the manuscript as they find it, so they replace what earlier ones left open.
        self.open = [item for item in self.open if item['check'] != LIKENESS]
        clean, repairs, left, undone = 0, 0, None, ''
        for round_number in range(1, LIKENESS_ROUNDS + 1):
            start = (round_number - 1) * LIKENESS_PAPERS
            keys = [order[(start + i) % len(order)] for i in range(LIKENESS_PAPERS)]
            tex = read_file(self.out / 'paper.tex')

            def read(output):
                report = self.load(output / 'likeness.json')
                problems = check_likeness(report)
                if problems:
                    raise Unusable(problems)
                return report

            files = {'paper.tex': tex, 'references.bib': self.materials['bibliography'],
                     **{f'exemplars/{key}.tex': self.papers[key] for key in keys}}
            prompt = LIKENESS_PROMPT.format(section=section,
                                            papers=', '.join(f'`exemplars/{key}.tex`' for key in keys))
            report = self.session('likeness', prompt, files, read, self.assessor,
                                  check={None: 'the last reading of the manuscript beside real papers'})
            if report is None:
                continue  # not made (session): it counts as one of the readings and confirms nothing
            departures = report['departures']
            self.event('likeness', round=round_number, exemplars=keys, likeness=report['likeness'], departures=departures)
            if not departures:
                clean += 1
                if clean == LIKENESS_CLEAN:
                    return True
                continue
            clean, left = 0, departures
            if round_number == LIKENESS_ROUNDS:
                # What the last reading found is open until the narrow repair and the reading of its changes are done.
                self.open.append({'check': LIKENESS, 'after_repairs': repairs, 'problems': departures})
                self.narrow_begin(LIKENESS)
                return self.narrow_finish()
            # A repair that changed a part has recorded that the manuscript is to be read by itself again; one
            # that kept every passage, or whose changes were put back, leaves nothing to read again.
            repair = self.repaired('likeness', departures,
                                   [named_part(self.plan, departure.get('section')) for departure in departures])
            repairs += 1
            if repair is None:
                return False
            undone = repair.get('undone', '')
        if left:
            # Reached with one clean reading after the last repair, or with none where a reading was not made. Where
            # the changes of that repair were put back, the reason says that first.
            reason = (undone + ' ' if undone else '') + (ONCE_CONFIRMED if clean else NOT_CONFIRMED)
            self.open.append({'check': LIKENESS, 'after_repairs': repairs,
                              'problems': [{**departure, 'open_because': reason} for departure in left]})
        self.save()
        return True

    def compare(self):
        """Every numbered statement against the statement of its element; a repair follows all but the last comparison.

        The statements are compared section by section, the sections side by side: each session has the
        statements of one section and the records of their elements. A difference that the last
        comparison finds is open, and the stages after this one are made all the same: they do not
        depend on that statement, and the pass that later acts on it does not make them. A repair
        after which the manuscript still fails is put back (repaired): the statements then keep the
        verdicts they have, and the differences stay open with that reason. False only when the
        manuscript is left failing."""
        # In a run that was not stopped, the manuscript has just been read. In one that is continued inside this
        # stage, a repair of what an earlier comparison found may have rewritten it since; it is read first.
        if not self.read_again():
            return False
        home = {item['label']: item['section'] for item in self.plan['statements']}
        for round_number in range(1, COMPARISON_ROUNDS + 1):
            tex, spans, rows = self.assemble()
            verdicts = self.compare_by_section(rows, tex, spans, home, 'the numbered statements of this section')
            # Keep earlier verdicts only for the same comparison context.
            self.compared = {**{row['label']: self.compared[row['label']] for row in rows
                                if row['comparison']['verdict'] != 'not compared'},
                             **self.kept_verdicts(verdicts, rows)}
            self.save()
            differing = [{'label': row['label'], 'difference': self.compared[row['label']]['difference']} for row in rows
                         if row['label'] in self.compared and self.compared[row['label']]['verdict'] == 'differs']
            # A disagreement inside an element's record is reported beside the paper; no repair of the manuscript removes it.
            disagreements = [{'label': label, 'record_disagreement': judged['record_disagreement']}
                             for label, judged in self.compared.items() if judged['record_disagreement']]
            self.event('comparison', round=round_number, differing=differing, record_disagreements=disagreements)
            self.assemble()
            if not differing:
                return True
            if round_number == COMPARISON_ROUNDS:
                self.open = [item for item in self.open if item['check'] != COMPARISON]
                self.open.append({'check': COMPARISON, 'after_repairs': COMPARISON_ROUNDS - 1, 'problems': differing})
                self.save()
                return True
            # A repair that changed a part corrected statements and adjusted proofs, so the manuscript is read by
            # itself again before its statements are compared once more; the last thing done is then a comparison.
            repair = self.repaired('comparison', differing, [home[item['label']] for item in differing])
            if repair is None:
                return False
            if 'undone' in repair:
                # The manuscript is the text that was compared, so its verdicts stand and it is not compared again.
                # Each difference stays open with what became of its repair.
                self.open = [item for item in self.open if item['check'] != COMPARISON]
                self.open.append({'check': COMPARISON, 'after_repairs': round_number, 'problems': [
                    {**item, 'open_because': KEPT + answer['note'] if answer['action'] == 'kept' else repair['undone']}
                    for item, answer in zip(differing, repair['response'])]})
                self.save()
                return True
            if not self.read_again():
                return False

    @staticmethod
    def kept_verdicts(verdicts, rows):
        """Keep the comparison with the version of the manuscript and records the reader saw."""
        contexts = {row['label']: row['comparison_context_sha256'] for row in rows}
        return {v['label']: {'verdict': v['verdict'], 'difference': v.get('difference') or '',
                             'record_disagreement': v['record_disagreement'] if is_text(v.get('record_disagreement')) else '',
                             'context': contexts[v['label']]} for v in verdicts}

    def record_differences(self, rows, verdicts):
        """Keep differences open unless the verdict completes a restatement."""
        judged = {v['label']: v for v in verdicts}
        texts = {row['label']: row['paper_statement'] for row in rows}
        restated = set()
        for entry in self.closed:
            if entry['kind'] != 'restated' or entry['verdict'] != 'not compared':
                continue
            label = entry['label']
            if label in judged and texts[label] != entry['before']:
                verdict = judged[label]
                entry.update(after=texts[label], verdict=verdict['verdict'],
                             difference_after=verdict.get('difference') or '')
                restated.add(label)

        item = next((item for item in self.open if item['check'] == COMPARISON), None)
        problems = [p for p in (item['problems'] if item else []) if p['label'] not in judged]
        problems.extend({'label': v['label'], 'difference': v['difference'], 'open_because': DIFFERS_LATE}
                        for v in verdicts if v['verdict'] == 'differs' and v['label'] not in restated)
        self.open = [other for other in self.open if other['check'] != COMPARISON]
        if problems:
            self.open.append({'check': COMPARISON, 'after_repairs': item['after_repairs'] if item else 0,
                              'problems': problems})

    def compare_rows(self, rows, tex, spans, *, record=None):
        """Compare once the numbered statements of these rows of the correspondence, whose present text has no verdict.

        The sections are compared side by side, each by a session that is told that it has only the
        statements that were not compared. The verdicts are kept with those of the other statements,
        and returned."""
        home = {item['label']: item['section'] for item in self.plan['statements']}
        listed = ('only statements in this section without a current comparison. A repair may have changed '
                  'the text or notation, or an earlier comparison may have missed the statement')
        verdicts = self.compare_by_section(rows, tex, spans, home, listed)
        self.compared.update(self.kept_verdicts(verdicts, rows))
        # A resumed run skips rows with current verdicts. Save their findings with the verdicts.
        if record is not None:
            record(rows, verdicts)
        self.save()
        self.event('comparison', round=1 + sum(event['event'] == 'comparison' for event in self.log),
                   statements=[row['label'] for row in rows],
                   differing=[{'label': v['label'], 'difference': v['difference']}
                              for v in verdicts if v['verdict'] == 'differs'],
                   record_disagreements=[{'label': v['label'], 'record_disagreement': v['record_disagreement']}
                                         for v in verdicts if is_text(v.get('record_disagreement'))])
        return verdicts

    def compare_by_section(self, rows, tex, spans, home, listed):
        """Group rows once and collect completed comparisons in manuscript order."""
        groups = {}
        for row in rows:
            groups.setdefault(home[row['label']], []).append(row)
        results = self.side_by_side([
            lambda section=section: self.compare_section(section, groups[section['id']], tex, spans, listed)
            for section in self.plan['sections'] if section['id'] in groups])
        return [verdict for result in results if result for verdict in result]

    def compare_section(self, section, rows, tex, spans, listed):
        """One session that compares the numbered statements of one section; its verdicts, in their order.

        None when the comparison was not made (session); each of these statements is then recorded as
        not compared for that reason."""
        labels = [row['label'] for row in rows]

        def read(output):
            verdicts = self.load(output / 'comparison.json', list)
            if not judged_in_order(verdicts, labels):
                raise Unusable(['output/comparison.json has one object for each entry of statements.json, in their order, '
                                'with its "label", a "verdict" of "same" or "differs", and for "differs" the "difference"'])
            return verdicts

        entries = [{key: row[key] for key in ('label', 'number', 'element', 'record_statement', 'lean_statement',
                                              'paper_statement')} for row in rows]
        files = {'paper-method.md': method_sections('When one element can replace another',
                                                    'Matching a numbered statement to its declaration'),
                 'paper.tex': tex,
                 'statements.json': json.dumps(entries, ensure_ascii=False, indent=2) + '\n',
                 'records.md': render_records(self.materials, {row['element'] for row in rows}, self.layout),
                 **{name: text for name, text in self.records().items() if name.startswith('elements')}}
        lines = next(f'This section occupies {line_range(a, b)}.' for name, a, b in spans if name == section['id'])
        return self.session('compare', COMPARE_PROMPT.format(title=section['title'], spans=lines, listed=listed), files,
                            read, self.assessor, section['id'],
                            check_versions={row['label']: row['comparison_context_sha256'] for row in rows},
                            check={row['label']: f"the comparison of {row['number']} (\\label{{{row['label']}}}) with "
                                                 f"the element `{row['element']}` that it states" for row in rows})

    # -- what the readings left open ----------------------------------------------------------------------

    def resolve(self):
        """The stage `resolve`: one session closes the findings that the readings left open; False as the other stages.

        The session may change wording and structure, so it can return a plan with other sections and
        other numbered statements. What it returns is accepted when the plan passes the check of the
        plan and every section of the plan has a part. In a run that keeps its title (produce) the
        plan also has to have the title that the manuscript has: the prompt says that the title stays
        and why, and a plan with another title is sent back. The steps, each recorded in the state
        when it is complete, so that a run that is stopped is continued at the step it was in:

          session  the session is launched, and what it returned is kept in <out>/resolve: the plan and
                   every part of the manuscript as it now is. The plan and the parts that the
                   manuscript has until then are kept in <out>/resolve/before, and the record of the
                   state keeps under `before` the verdicts of the comparison, the open list and
                   whether the manuscript is to be read again. Drop verdicts and differences for
                   labels the new plan removes. For surviving labels, assemble checks the manuscript
                   parts, plan and element records against the versions compared. Moving a statement
                   can invalidate every comparison, even if its own wording stays the same.
          place    the parts and the plan of <out>/resolve take the place of those in <out>: the parts
                   of sections that are gone are removed, and the layout is made from the new plan. The
                   correspondence file follows by itself, since it is made from the plan and the parts.
          settle   the manuscript is assembled, checked by machine and typeset, with the repairs that
                   this needs, as after any repair. The findings of the readings are then closed: one
                   that the session answered with a reason goes to the list `kept`. When the
                   manuscript still fails after those repairs, the step `undo` follows in the place of
                   this closing and of `read`. A repair of this step can change a part that the
                   session left as it was, as when the session returned another plan and no part
                   and the machine checks then held the manuscript to that plan. The state then
                   records that the manuscript is to be read again, as for a part that the session
                   changed.
          read     when a part changed, by the session or by a repair of the step `settle`, the
                   manuscript is read by itself again (read_again), which ends in a narrow repair.
                   What that repair leaves is answered with the reason it gives, and goes to `kept`
                   as well.
          undo     the plan and the parts of <out>/resolve/before take their place in <out> again, and
                   the verdicts, the open list and the record of the reading are those kept under
                   `before`. The manuscript is checked and typeset once more, without repairs. The
                   findings of the readings are closed as in `settle`, and one that the session
                   answered by a change goes to `kept` too, with RESOLVE_UNDONE as its reason. The
                   manuscript is then the text that the readings left, so it is not read again.

        The stage `coverage` follows. False only when the manuscript is left failing its machine checks
        or its typesetting: by a repair that follows the reading of the step `read`, or in the step
        `undo`, by the manuscript that passed both before the session. The findings of the readings
        then stay open with that."""
        state = self.resolving
        if state is None:
            taken = [(item['check'], problem) for item in self.open if item['check'] in READINGS
                     for problem in item['problems']]
            if not taken:
                return True
            findings = [{'finding': number, 'check': check, 'reported': problem}
                        for number, (check, problem) in enumerate(taken, 1)]
            plan, parts, response = self.resolve_session(findings)
            folder = self.out / 'resolve'
            shutil.rmtree(folder, ignore_errors=True)
            (folder / 'parts').mkdir(parents=True)
            write_json(folder / 'plan.json', plan)
            for name, text in parts.items():
                write_text(folder / 'parts' / (name + '.tex'), text)
            # The manuscript as it stands, in the form of what the session returned (place_resolution): the step
            # `undo` puts it back when the manuscript of the session fails.
            (folder / 'before' / 'parts').mkdir(parents=True)
            write_json(folder / 'before' / 'plan.json', self.plan)
            for name, text in self.parts.items():
                write_text(folder / 'before' / 'parts' / (name + '.tex'), text)
            old, new = ({item['label']: item['element'] for item in each['statements']} for each in (self.plan, plan))
            state = {'step': 'place', 'findings': findings, 'response': response, 'plan': plan != self.plan,
                     'changed': sorted(name for name in parts if self.parts.get(name) != parts[name]),
                     'removed': sorted(name for name in self.parts if name not in parts),
                     'before': {'compared': self.compared, 'open': json.loads(json.dumps(self.open)),
                                'rewritten': self.rewritten}}
            with self.lock:
                # assemble checks saved verdicts against the full manuscript and plan.
                self.compared = {label: judged for label, judged in self.compared.items() if label in new}
                for item in self.open:
                    if item['check'] == COMPARISON:
                        item['problems'] = [problem for problem in item['problems'] if problem['label'] in new]
                self.open = [item for item in self.open if item['problems']]
                # Recorded before the parts are replaced, so that a run stopped just here still reads what was rewritten.
                self.rewritten = self.rewritten or bool(state['changed'] or state['removed'])
                self.resolving = state
                self.save()
        if state['step'] == 'place':
            plan, names = self.place_resolution()
            self.take_plan(plan, self.study)
            self.parts = {name: read_file(self.out / 'parts' / (name + '.tex')) for name in names}
            self.event('resolve', changed=state['changed'], removed=state['removed'], plan=state['plan'],
                       response=state['response'])
            state['step'] = 'settle'
            self.save()
        answers = {answer['finding']: answer for answer in state['response']}
        if state['step'] == 'settle':
            # A session that kept every passage left the manuscript as it was settled before.
            if (state['changed'] or state['removed'] or state['plan']) and not self.settle():
                # The manuscript before the session passed these checks. The changes of the session are given up.
                failed = next(item for item in self.open if item['check'] in (MACHINE, TYPESETTING))
                self.event('resolve undone', check=failed['check'], problems=failed['problems'])
                state['step'] = 'undo'
            else:
                # A repair of the settling can change a part that the session left as it was, as when the session
                # returned another plan and no part. The manuscript is then read again as after a part that the
                # session changed, and that is recorded here, against the parts as the session returned them.
                returned = self.out / 'resolve' / 'parts'
                self.rewritten = self.rewritten or any(text != read_file(returned / (name + '.tex'))
                                                       for name, text in self.parts.items())
                self.kept += [{'check': entry['check'], 'finding': entry['reported'],
                               'reason': answers[entry['finding']]['note']}
                              for entry in state['findings'] if answers[entry['finding']]['action'] == 'kept']
                self.open = [item for item in self.open if item['check'] not in READINGS]
                state['step'] = 'read'
            self.save()
        if state['step'] == 'undo':
            before = state['before']
            plan, names = self.place_resolution(self.out / 'resolve' / 'before')
            self.take_plan(plan, self.study)
            self.parts = {name: read_file(self.out / 'parts' / (name + '.tex')) for name in names}
            self.compared, self.open, self.rewritten = before['compared'], before['open'], before['rewritten']
            if not self.settle(0):
                return False
            self.kept += [{'check': entry['check'], 'finding': entry['reported'],
                           'reason': answers[entry['finding']]['note'] if answers[entry['finding']]['action'] == 'kept'
                           else RESOLVE_UNDONE} for entry in state['findings']]
            self.open = [item for item in self.open if item['check'] not in READINGS]
            self.resolving = None
            self.save()
            shutil.rmtree(self.out / 'resolve', ignore_errors=True)
        if state['step'] == 'read':
            if not self.read_again():
                return False
            self.kept += [{'check': item['check'], 'reason': problem.get('open_because', ''),
                           'finding': {key: value for key, value in problem.items() if key != 'open_because'}}
                          for item in self.open if item['check'] in READINGS for problem in item['problems']]
            self.open = [item for item in self.open if item['check'] not in READINGS]
            self.resolving = None
            self.save()
            shutil.rmtree(self.out / 'resolve', ignore_errors=True)
        return True

    def place_resolution(self, folder=None):
        """Put the parts and the plan that <out>/resolve holds in the place of those in <out>; the plan and its part names.

        `folder` is <out>/resolve/before when the manuscript that the session replaced is put back
        (resolve, step `undo`). Every part of the manuscript of the folder is written, the parts of
        sections that its plan does not have are removed, and the plan is written last. Doing it again
        changes nothing, so a run that was stopped while it did this does it again (take_up)."""
        folder = folder or self.out / 'resolve'
        plan = read_json(folder / 'plan.json')
        names = ['abstract'] + [section['id'] for section in plan['sections']]
        (self.out / 'parts').mkdir(exist_ok=True)
        for name in names:
            write_text(self.out / 'parts' / (name + '.tex'), read_file(folder / 'parts' / (name + '.tex')))
        for path in sorted((self.out / 'parts').glob('*.tex')):
            if path.stem not in names:
                path.unlink()
        write_json(self.out / 'plan.json', plan)
        return plan, names

    def resolve_session(self, findings):
        """The session that resolves the open findings of the readings: the plan, every part as it now is, its answers."""
        tex, spans, _ = self.assemble()
        understanding = next((event['understanding'] for event in reversed(self.log) if event['event'] == 'reading'), None)

        def read(output):
            response = self.load(output / 'response.json', list)
            if not answered_each(response, len(findings)):
                raise Unusable([f'In output/response.json, give one object per finding in order (expected {len(findings)}). '
                                'Use the integer "finding" from each entry in findings.json. '
                                'Include a nonempty "note" and set "action" to "revised" or "kept".'])
            plan, problems = self.plan, []
            if (output / 'plan.json').is_file():
                plan = self.load(output / 'plan.json')
                problems = check_plan(self.materials, plan, self.keys(), prior=self.plan)
                if not problems and plan.get('exemplars') != self.plan['exemplars']:
                    problems = ['Copy "exemplars" from plan.json in the original order. The plan and study.md '
                                'use that selection.']
                if self.keep_title and plan.get('title') != self.plan['title']:
                    problems.append(TITLE_KEPT)
                if problems:
                    raise Unusable(['output/plan.json: ' + problem for problem in problems])
            names = ['abstract'] + [section['id'] for section in plan['sections']]
            written = written_parts(output, names)
            parts = {name: written.get(name, self.parts.get(name)) for name in names
                     if name in written or name in self.parts}
            problems += [f'Write the full text of section `{name}` from output/plan.json to output/{name}.tex.'
                         for name in names if name not in parts]
            if problems:
                raise Unusable(problems)
            if plan == self.plan and parts == self.parts and any(r['action'] == 'revised' for r in response):
                raise Unusable(['output/response.json reports a revision, but neither the plan nor the parts changed. '
                                'Return the complete revised plan in output/plan.json if you changed it. Return each '
                                'revised part in output/<name>.tex using its filename from parts/.'])
            return plan, parts, [{'finding': number, 'action': r['action'], 'note': r['note'].strip()}
                                 for number, r in enumerate(response, 1)]

        files, papers = self.whole_kit()
        files.update({'paper.tex': tex,
                      'findings.json': json.dumps({'understanding': understanding, 'findings': findings},
                                                  ensure_ascii=False, indent=2) + '\n',
                      **{f'parts/{name}.tex': text for name, text in self.parts.items()}})
        prompt = RESOLVE_PROMPT.format(
            spans=part_spans(spans),
            papers=papers, titles=RESOLVE_TITLES[self.keep_title], title_kept=RESOLVE_TITLE_KEPT if self.keep_title else '',
            plan_keys=plan_revision_instructions(self.plan, self.materials, writers=False), **self.research_note())
        return self.session('resolve', prompt, files, read, self.writer)

    # -- the running text -----------------------------------------------------------------------------------

    def cover(self):
        """The stage `coverage`: the running text of every section against the elements; False as narrow_run.

        First compare numbered statements without a current verdict. After a change to the
        manuscript or plan, this includes all numbered statements. Differences stay open.
        Then, for each section, a session reports the sentences of the running text and the formulas of a proof that are
        referred to from outside it, that assert mathematics which no element states. When the paper
        is written from a draft that carries the words of the cited works, the session also reports
        each sentence about a cited work that none of those words supports (cover_section). What is
        reported goes to one narrow repair, which cuts a passage, rewords it, or moves a derivation
        into the proof that uses it (repair_session, move_faults), and whose changes are read
        (narrow_run). The sections that the repair changed are covered once more. What is reported
        then is open, and so is what the repair left open in a section that was not covered again:
        one that it did not change, or one whose second covering was not made (session). No further
        round follows. A run that was stopped inside the repair, the reading of its changes or the
        second covering is continued there."""
        if not self.narrowing(COVERAGE):
            tex, spans, rows = self.assemble()
            rows = [row for row in rows if row['comparison']['verdict'] == 'not compared']
            if rows:
                self.compare_rows(rows, tex, spans, record=self.record_differences)
                tex, spans, _ = self.assemble()  # the correspondence file with these verdicts
            found = self.cover_sections([section['id'] for section in self.plan['sections']], tex, spans)
            self.open = [item for item in self.open if item['check'] != COVERAGE]
            problems = [finding for findings in found.values() for finding in findings]
            if not problems:
                self.save()
                return True
            # What was found is open until the narrow repair, the reading of its changes and the second covering are done.
            self.open.append({'check': COVERAGE, 'after_repairs': 0, 'problems': problems})
            self.narrow_begin(COVERAGE)
        passed = self.narrow_run()
        self.narrow_end(self.cover_again() if passed else None)
        return passed

    def cover_sections(self, ids, tex, spans, *, closing=False, entries=None):
        """Sessions that compare the running text of the sections `ids` with the elements, side by side.

        Returns for each of these sections what its session reported, in the order of the paper; a
        section without running text has no session and nothing reported. A section whose comparison
        was not made (session) is left out: nothing speaks for its text as it stands, so a caller
        that puts the result in the place of what was open or recorded leaves that section as it was."""
        if entries is None:
            entries = running_text(self.plan, self.parts, spans)
        sections = [section for section in self.plan['sections'] if section['id'] in ids]
        covered = [section for section in sections if entries[section['id']]]
        results = self.side_by_side([lambda section=section: self.cover_section(section, entries[section['id']], tex, spans)
                                     for section in covered])
        found = {section['id']: [] for section in sections}
        found.update({section['id']: result for section, result in zip(covered, results)})
        found = {sid: findings for sid, findings in found.items() if findings is not None}
        if closing:
            # On resumption the coverage event will mark these sections as processed.
            # Save their findings first, retaining earlier findings for skipped sections.
            home = part_homes(self.plan)
            self.closed = [entry for entry in self.closed if entry['kind'] != 'uncovered'
                           or home.get(named_part(self.plan, entry.get('section'))) not in found] \
                + [{'kind': 'uncovered', **finding} for findings in found.values() for finding in findings]
            self.save()
        if covered:  # where no section has running text nothing was compared, and the log receives no event
            self.event('coverage', round=1 + sum(event['event'] == 'coverage' for event in self.log),
                       sections=[section['id'] for section in covered],
                       uncovered=[finding for findings in found.values() for finding in findings])
        return found

    def cover_section(self, section, entries, tex, spans):
        """One session that compares the running text of one section with the elements; what it reports, as findings,
        or None when the comparison was not made (session)."""
        elements, numbers = self.layout.elements, {entry['entry']: entry for entry in entries}
        first = section is self.plan['sections'][0]
        # What the cited works say at the places where the records cite them, when the draft carries it: the
        # sentences of the running text about the literature are then held to these quotations.
        store = (self.sketched or {}).get('attributions') or []
        keys = set(self.materials['bibliography_keys'])

        def read(output):
            found = self.load(output / 'coverage.json', list)
            # A finding names the element that comes nearest, or, for a sentence about a cited work, the work.
            named = lambda item: (store and isinstance(item['source'], str) and item['source'] in keys) \
                if 'source' in item else item.get('nearest') in elements
            if not all(isinstance(item, dict) and not isinstance(item.get('entry'), bool) and item.get('entry') in numbers
                       and is_text(item.get('quote')) and is_text(item.get('difference')) and named(item) for item in found):
                raise Unusable(['output/coverage.json is an array, empty when there are no unsupported claims. Each '
                                'object has "entry", the number of an entry of text.json, "quote" and "difference" as '
                                'texts that are not empty, and "nearest", the name of an element as elements.md gives it'
                                + (', or in its place "source", a key of references.bib, for a sentence about a cited '
                                   'work' if store else '')])
            loose = [item['entry'] for item in found
                     if collapsed(item['quote']) not in collapsed(numbers[item['entry']]['text'])]
            if loose:
                raise Unusable(['output/coverage.json: "quote" is copied exactly from the text of its entry, without a word '
                                'left out or changed, because the passage is later found in the manuscript by it; it is '
                                'not in ' + ('entry ' if len(loose) == 1 else 'the entries ')
                                + ', '.join(str(entry) for entry in loose)])
            return found

        files = {'paper-method.md': method_sections('The reader', 'What the running text asserts',
                                                    'Results from the literature'),
                 'paper.tex': tex,
                 'text.json': json.dumps(entries, ensure_ascii=False, indent=2) + '\n',
                 'records.md': render_section_records(self.materials, section, self.layout),
                 **{name: text for name, text in self.records().items() if name.startswith('elements')},
                 **({'attributions.json': json.dumps(store, ensure_ascii=False, indent=2) + '\n',
                     'references.bib': self.materials['bibliography']} if store else {})}
        lines = ' '.join(f"{'The abstract' if name == 'abstract' else 'This section'} occupies {line_range(a, b)}."
                         for name, a, b in spans if name == section['id'] or (first and name == 'abstract'))
        prompt = COVER_PROMPT.format(
            title=section['title'], spans=lines, scope=' and the abstract' if first else '',
            abstract=' or "abstract"' if first else '',
            main=COVER_ABSTRACT.format(name=self.materials['main']) if first else '',
            attributions=('- `attributions.json` pairs record sentences with quotations from the cited works. '
                          '`references.bib` lists the works by key.\n')
            if store else '',
            literature=COVER_ATTRIBUTIONS if store else COVER_LITERATURE,
            sourced=' and the supplied evidence supports every attribution' if store else '',
            source=COVER_SOURCE if store else '')
        title = collapsed(section['title'])
        found = self.session('cover', prompt, files, read, self.assessor, section['id'],
                             check={None: f'the comparison of the running text of the section "{title}" with the elements'})
        if found is None:
            return None  # not made (session): the record says so, and cover_sections leaves the section out

        def where(entry):
            if entry['part'] == 'abstract':
                return 'the abstract'
            return (f'the running text of the section "{title}"' if entry['kind'] == 'running text'
                    else f"the formula {', '.join(entry['labels'])} in a proof of the section \"{title}\"")

        return [{'where': where(numbers[item['entry']]),
                 'section': 'abstract' if numbers[item['entry']]['part'] == 'abstract' else 'sec:' + section['id'],
                 'quote': item['quote'].strip(), 'asserts': item['asserts'].strip() if is_text(item.get('asserts')) else '',
                 'nearest': '' if 'source' in item else item['nearest'],
                 **({'source': item['source']} if 'source' in item else {}),
                 'difference': item['difference'].strip()} for item in found]

    def cover_again(self):
        """The running text of the sections that a narrow repair changed, compared with the elements once more.

        Check every section with an edited part, counting the abstract with the introduction.
        Also check a section if references elsewhere change which displays in its proofs count
        as results. Return the findings for each section, using an empty list when there
        are none. narrow_end puts that in the place
        of what was open in those sections. A section whose comparison was not made (session) is not
        among them, so what the repair left open in it stays open."""
        before = {name: read_file(self.out / 'narrow' / 'before' / (name + '.tex')) for name in self.parts}
        home = part_homes(self.plan)
        changed = {home[name] for name in self.parts if self.parts[name] != before[name]}
        if not changed:
            return {}
        tex, spans, _ = self.assemble()
        # Use identical offsets here so that line shifts in earlier parts do not trigger a comparison.
        earlier = running_text(self.plan, before, spans)
        current = running_text(self.plan, self.parts, spans)
        changed.update(sid for sid in current if current[sid] != earlier[sid])
        return self.cover_sections(changed, tex, spans, entries=current)

    @staticmethod
    def new_displays(before, after):
        """Sections with a new or revised proof display used outside its proof, ignoring line shifts."""
        def displays(entries):
            return {(tuple(entry['labels']), entry['text']) for entry in entries if 'labels' in entry}

        return {sid for sid in after if displays(after[sid]) - displays(before[sid])}

    def cover_repaired(self):
        """Recheck sections edited for LaTeX and any new or revised displays used outside their proofs.

        A closing pass settles the manuscript after it has restated statements or taken passages out
        (close), and a run that is continued after such a pass was stopped settles it again
        (after_writing). The settling can launch a repair of the LaTeX, and what that session writes
        outside the numbered statements has been compared with nothing. So each section of which
        such a repair changed a part is compared with the elements once more (cover_sections), the
        abstract with the first section. What is reported is entered in `closed` and stays in the
        paper: no repair follows, as none follows for a numbered statement that such a repair changed.
        The log identifies parts due for comparison through a `coverage due` event before each
        write and a `repair` event for the group, unless a later `coverage` event names the section. No event names
        a section without running text, so such a section stays due, and each later call finds again
        that it has nothing to compare. A run that had no closing pass launches nothing here."""
        begun = next((number for number, event in enumerate(self.log) if event['event'] == 'closing'), len(self.log))
        home = part_homes(self.plan)
        due = set()
        for event in self.log[begun:]:
            if event['event'] in ('coverage due', 'repair'):
                due |= {home[name] for name in event['changed'] if name in home}
            elif event['event'] == 'coverage':
                due -= set(event['sections'])
        if not due:
            return
        tex, spans, _ = self.assemble()
        self.cover_sections(due, tex, spans, closing=True)

    def instances(self):
        """The numbered statements for which the draft proposes a proof from a cited general theorem.

        The draft that the paper is written from lists, under "instances", the elements that the
        session which looked for sources found to be an instance of a theorem of the literature, each
        with the work, the place in it, the theorem and the specialisation (instance_lines). Returned
        are those whose element the plan numbers and proves, each with its label, the section that
        writes its proof, and what the draft says of it. The correspondence file names the theorem
        with such a statement (assemble). A paper that is not written from a draft has none."""
        found = []
        for entry in (self.sketched or {}).get('instances') or []:
            item = self.layout.numbered.get(entry.get('element'))
            proof = proof_section(self.layout.proof_of(item)) if item else None
            if proof in self.layout.ids and entry.get('key') in self.materials['bibliography_keys']:
                found.append({'label': item['label'], 'proof': proof, **{key: entry[key] for key in
                                                                        ('element', 'key', 'where', 'states', 'specialisation')}})
        return found

    def text_digest(self):
        """What a check of the places speaks for: the parts as they stand, and what the plan does with the other elements."""
        return sha256_text(json.dumps([sorted(self.parts.items()), self.plan['others']], sort_keys=True))

    def place(self):
        """The stage `placement`: where the manuscript has the elements that the paper gives no number; always True.

        The correspondence file says of every element without a number what the plan did with it: into
        which proofs or into which section it was absorbed, or which section cites it. The writers
        wrote the sections from that plan. A repair can reword such a sentence, move it into a proof
        or cut it. So when a part is no longer as its writer left it, one session reads the
        manuscript as it stands and says of each of these elements whether the manuscript has its
        content, and where. What it says stands in the correspondence file under "in_text" of the
        element, and no repair follows it. The check is made once for a text: at the end of the
        stages, and again after a pass that changed a part (act, close, typeset_only). A manuscript that no repair
        changed needs none, and its elements carry no "in_text". When the check was not made
        (session), they carry none either, and the file lists the check under "not_done"."""
        entries = [item for item in self.plan['others'] if item['treatment'] in ('absorbed', 'cited')]
        digest = self.text_digest()
        if not entries or (self.placed or {}).get('digest') == digest:
            return True
        tex, spans, _ = self.assemble()
        elements = self.layout.elements
        labels = {item['element']: item['label'] for item in self.plan['statements']}
        listed = [{'element': item['element'],
                   'statement': elements[item['element']]['statement'] or lean_form(elements[item['element']]),
                   'treatment': item['treatment'],
                   'planned': [labels.get(target) or 'sec:' + target for target in item['into']]
                   if item['treatment'] == 'absorbed' else ['sec:' + item['section']]} for item in entries]
        names = [entry['element'] for entry in listed]

        def read(output):
            found = self.load(output / 'placement.json', list)
            if [entry.get('element') if isinstance(entry, dict) else None for entry in found] != names \
                    or not all(isinstance(entry.get('found'), bool) and isinstance(entry.get('where', ''), str)
                               and isinstance(entry.get('note', ''), str)
                               and (not entry['found'] or entry.get('where', '').strip()) for entry in found):
                raise Unusable(['output/placement.json has one object for each entry of placed.json, in their order, with '
                                'its "element", "found" as true or false, "where" as a text that is not empty when the '
                                'element is found, and "note" as a text'])
            return {entry['element']: {'found': entry['found'],
                                       'where': entry.get('where', '').strip() if entry['found'] else '',
                                       'note': entry.get('note', '').strip()} for entry in found}

        files = {'paper.tex': tex, 'placed.json': json.dumps(listed, ensure_ascii=False, indent=2) + '\n',
                 **{name: text for name, text in self.records().items() if name.startswith('elements')}}
        lines = ' '.join(f"{'The abstract' if name == 'abstract' else 'Section sec:' + name} occupies {line_range(a, b)}."
                         for name, a, b in spans)
        found = self.session('place', PLACE_PROMPT.format(spans=lines), files, read, self.assessor,
                             check={None: 'the check of where the manuscript incorporates or cites unnumbered elements'})
        self.placed = {'digest': digest, 'found': found}
        self.save()
        if found is not None:
            self.event('placement', missing=[name for name in names if not found[name]['found']])
        self.assemble()
        return True

    def after_writing(self):
        """The checks, the readings and the comparison of the manuscript, each stage once.

        The manuscript is settled first, in a run that is continued as in a new one, so that paper.tex is
        the parts as they stand. state.json then says which stages are complete; a stage that was begun
        and not ended is made again from its start, which every stage allows, since each works on the
        parts as they stand and is bounded. So is a stage that left the manuscript failing: the run
        ended there, state.json records the stage as not passed, and a run that is continued from
        that end (produce) settles the manuscript anew, with its full number of repairs, and makes the
        stage again."""
        # The parts as their writers left them are the text for which the plan says where each element without a
        # number stands. A check of that (place) is due once a repair has changed a part.
        if self.placed is None and not self.done:
            self.placed = {'digest': self.text_digest(), 'found': None}
            self.save()
        # A narrow repair that is under way settles the manuscript itself, from the text that was read. So does the
        # stage `resolve` up to its reading, which puts the manuscript back when it fails with what the session returned.
        settles = self.narrow is not None or (self.resolving or {}).get('step') in ('place', 'settle', 'undo')
        # A stage that left the manuscript failing is made again, after the manuscript is settled anew.
        self.done = {name: passed for name, passed in self.done.items() if passed}
        if not (settles or self.settle()):
            return
        for name, method in STAGES:
            if name not in self.done:
                self.done[name] = bool(getattr(self, method)())
                self.save()
            if not self.done[name]:
                return
        # A pass over what a finished run left open ends with the check of the places (act, close), and a closing
        # pass before that with the comparison of the sections that a repair of the LaTeX changed (cover_repaired).
        # A run that is continued after such a pass was stopped there comes here with every stage complete, and
        # both are made now, for the text as the pass left it. For a text that was checked, and in a run that had
        # no closing pass, they launch nothing.
        self.cover_repaired()
        self.place()

    def finish(self, *, recheck=True):
        _, _, rows = self.assemble()
        # A resumed pass can start after its last typesetting with a new title page.
        if self.recipe and not (self.out / 'paper.pdf').is_file() and not any(
                item['check'] in (MACHINE, TYPESETTING) for item in self.open):
            self.settle(0)
        # A last edit, including one in running prose, may have changed a convention.
        # Compare the finished text once. Leave any difference for the reader.
        tex, spans, rows = self.assemble()
        if recheck and self.done.get('comparison') and not any(
                item['check'] in (MACHINE, TYPESETTING) for item in self.open):
            pending = [row for row in rows if row['comparison']['verdict'] == 'not compared'
                       and 'not_done' not in row['comparison']]
            if pending:
                with stops_recorded(self):
                    self.compare_rows(pending, tex, spans, record=self.record_differences)
                _, _, rows = self.assemble()
        uncompared = [{'label': row['label'], 'number': row['number']}
                      for row in rows if row['comparison']['verdict'] == 'not compared' and 'not_done' not in row['comparison']]
        self.open = [item for item in self.open if item['check'] != UNCOMPARED]
        if uncompared:
            self.open.append({'check': UNCOMPARED, 'after_repairs': 0, 'problems': uncompared})
        self.save()
        status = 'open_findings' if self.open else 'complete' if self.recipe else 'no_tex'
        self.event('end', status=status, open=list(self.open), kept=list(self.kept),
                   **({'closed': list(self.closed)} if self.closed else {}),
                   **({'not_done': list(self.undone)} if self.undone else {}))
        # The folder of the run and the name of an element can hold a character that the encoding of redirected
        # output lacks. It is printed as an escape (depmap.say), so that it does not end a finished run with an error.
        depmap.say(f'The manuscript is {self.out / "paper.tex"}. The log is {self.out / "log.json"}.')
        print('Review correspondence.json for statement comparisons and placement notes. Check the whole log '
              'for "not done" events, including earlier skips that no longer appear in the final summary.')
        for line in not_done_lines(self.undone):
            depmap.say(line)
        if self.closed:
            count = lambda kind: sum(entry['kind'] == kind for entry in self.closed)
            # A restatement with no current verdict is neither a match nor a reported difference.
            differing = sum(entry['kind'] == 'differs' or (entry['kind'] == 'restated' and entry['verdict'] == 'differs')
                            for entry in self.closed)
            print('See "closed" in the last end event of log.json for the results of the automatic closing pass.')
            if count('removed'):
                print('At the removal step, the quote for each "removed" finding was absent from the text selected '
                      'for comparison. A formula can remain in its proof once all outside references are gone.')
            # One line for each kind of what was done, with how many there are; a kind of which there is none has no line.
            for words, number in (
                    ('running-text findings closed at the removal step', count('removed')),
                    ('statements rewritten for another comparison', count('restated')),
                    ('statements still reported to differ from their elements', differing),
                    ('running-text findings reported after a late repair', count('uncovered')),
                    ('wide lines still present', count('wide'))):
                if number:
                    print(f'- {words}: {number}')
        if self.kept:
            print(f'The final end event in log.json lists {counted(len(self.kept), "reading finding")} under "kept". '
                  'Review the reasons for keeping the text.')
        if self.open:
            print('This paper pass ended with status open_findings. See the final end event in log.json.')
            for item in self.open:
                print(f"- {item['check']}: {len(item['problems'])} open")
            if self.gate is not None:
                # finalize shares its session limit with these calls and owns recovery.
                print('The package command handles follow-up work. Check its final result before acting.')
            elif any(item['check'] in (MACHINE, TYPESETTING) for item in self.open):
                if left_failing(written_end(self.log)):
                    print('The writing run failed machine checks or typesetting. ' + RETRY_WRITING)
                else:
                    print('A later pass failed on a finished manuscript. ' + RETRY_TYPESETTING)
            else:
                print('Use the same instance and --out with --open-findings --dry-run to list the findings. '
                      'Omit --dry-run to act on all of them or give numbers from that list after --open-findings.')
        if not self.recipe:
            if (self.out / 'paper.pdf').is_file():
                print('No TeX command was available for this pass. The PDF from the previous pass remains.')
            else:
                print('No TeX command was available (none of ' + ', '.join(ENGINES) + ' is on PATH, and --tex was not given), '
                      'so there is no paper.pdf.')
            if self.gate is None and not any(item['check'] == MACHINE for item in self.open):
                print('When TeX is available, use --typeset-only with the same instance and --out. '
                      'Omit --resume, --open-findings, --main and --from-draft.')
        elif (self.out / 'paper.pdf').is_file():
            depmap.say(f'The paper is {self.out / "paper.pdf"}.')
        return {'complete': 0, 'open_findings': 2, 'no_tex': 3}[status]

    # -- the last repair of findings, and the reading of what it changed ------------------------------------

    def narrowing(self, check):
        """Whether a narrow repair of findings of this check is under way, as in a run that was stopped inside one."""
        return self.narrow is not None and not self.narrow.get('pass') \
            and any(entry['check'] == check for entry in self.narrow['findings'])

    def narrow_begin(self, check=None, chosen=None, understanding=None, **more):
        """Begin the last repair of findings that the open list holds: keep the parts as they were read, and record it.

        `chosen` gives the findings as (number, check, position among the problems of the open item of that
        check); with `check` they are all the findings of that item, numbered from 1. The parts as they
        stand are those the reading read. They are kept in <out>/narrow/before, because the reading of the
        changes compares with them and puts back from them, and the state records the repair only when they
        are there."""
        if chosen is None:
            item = next(item for item in self.open if item['check'] == check)
            chosen = [(position + 1, check, position) for position in range(len(item['problems']))]
        problems = {item['check']: item['problems'] for item in self.open}
        folder = self.out / 'narrow'
        shutil.rmtree(folder, ignore_errors=True)
        (folder / 'before').mkdir(parents=True, exist_ok=True)
        for name, text in self.parts.items():
            write_text(folder / 'before' / (name + '.tex'), text)
        self.narrow = {'step': 'repair', 'understanding': understanding, **more,
                       'findings': [{'number': number, 'check': check, 'position': position,
                                     'finding': problems[check][position]} for number, check, position in chosen]}
        self.save()

    def narrow_finish(self):
        """The narrow repair that is under way, to its end, with the open list as it leaves it; False as narrow_run."""
        passed = self.narrow_run()
        self.narrow_end()
        return passed

    def narrow_run(self):
        """The last repair of findings, and the reading of what it changed; False only when the manuscript is left failing.

        If the reading of changes is skipped, the edits remain without a verdict.
        The steps, each recorded in the state when it is complete, so that a run that is stopped is
        continued at the step it was in:

          repair   repair sessions change the passages that the findings name. A repair that was stopped
                   is made again from the parts as they were read.
          settle   the manuscript is assembled, checked by machine and typeset, with the repairs of the
                   LaTeX that this needs. When it still fails after them, every change is undone.
          read     one session has the manuscript and every passage that now differs from the text that
                   was read, with its text before and after, the changes of the settling among them. It
                   says for each whether the change is sound and for which findings it was made, and
                   for each finding whether the changes answer it.
          undo     a change that was found unsound is put back as it was, and with it every other change
                   made for the same findings. The manuscript is then checked and typeset once more,
                   without repairs; when it fails, every change is undone.

        `left` then holds, for every finding that stays open, why: the repair session kept the text,
        or its change was undone, or its change was found not to answer it. A change that is sound and
        does not answer its finding stays, since the text is sound with it. No further round follows."""
        narrow = self.narrow
        before = {name: read_file(self.out / 'narrow' / 'before' / (name + '.tex')) for name in self.parts}
        changed = lambda: [name for name in self.parts if self.parts[name] != before[name]]
        if narrow['step'] == 'repair':
            self.keep({name: before[name] for name in changed()})
            sessions, response = [], []
            home = {item['label']: item['section'] for item in self.plan['statements']}
            for check, kind in NARROW_KINDS.items():
                taken = [entry for entry in narrow['findings'] if entry['check'] == check]
                if not taken:
                    continue
                items = [entry['finding'] for entry in taken]
                where = [home.get(item['label']) for item in items] if kind == 'comparison' \
                    else [named_part(self.plan, item.get('section')) for item in items]
                found = {'understanding': narrow['understanding'], 'findings': items} if kind == 'reading' else items
                report = self.repair(kind, found, where, narrow=True, numbers=[entry['number'] for entry in taken])
                sessions += report['sessions']
                response += report['response']
            narrow.update(step='settle', sessions=sessions, response=response)
            self.save()
        revised = [answer['finding'] for answer in narrow['response'] if answer['action'] == 'revised']
        kept = [{'number': answer['finding'], 'because': KEPT + answer['note']}
                for answer in narrow['response'] if answer['action'] == 'kept']
        if narrow['step'] == 'settle':
            if (changed() or narrow.get('typeset')) and not self.settle():
                # The text that was read passed these checks. The changes are given up, and the run goes on.
                failed = [item for item in self.open if item['check'] in (MACHINE, TYPESETTING)]
                self.open = [item for item in self.open if item not in failed]
                reason = FAILING + ' '.join(str(problem) for item in failed for problem in item['problems'])
                narrow.update(step='undo', restore_all=True,
                              left=kept + [{'number': number, 'because': reason} for number in revised])
                self.save()
            else:
                narrow['step'] = 'read'
                self.save()
        if narrow['step'] == 'read':
            tex, spans, _ = self.assemble()
            changes = self.changes(before, spans)
            left, undone = list(kept), {}
            # None without a change, and when the reading of the changes was not made (session): the changes then
            # stay in the paper as the repair left them, and the log carries no verdict on them.
            verdicts = self.read_changes(tex, changes) if changes else None
            if verdicts is not None:
                made_for = {change['change']: set(verdict['findings']) for change, verdict in zip(changes, verdicts['changes'])}
                unsound = {verdict['change']: verdict['reason'] for verdict in verdicts['changes'] if not verdict['sound']}
                # The changes made for one finding are one answer to it: they are undone together.
                gone = set(unsound)
                while True:
                    reopened = set().union(*(made_for[number] for number in gone))
                    more = {number for number, findings in made_for.items() if findings & reopened} - gone
                    if not more:
                        break
                    gone |= more
                for number in sorted(reopened):
                    own = [reason for change, reason in unsound.items() if number in made_for[change]]
                    left.append({'number': number, 'because': UNDONE + ' '.join(own or unsound.values())})
                left += [{'number': verdict['finding'], 'because': UNANSWERED + verdict['reason']}
                         for verdict in verdicts['findings'] if not verdict['answered'] and verdict['finding'] not in reopened]
                for name in dict.fromkeys(change['part'] for change in changes):
                    here = [change for change in changes if change['part'] == name]
                    positions = {position for position, change in enumerate(here) if change['change'] in gone}
                    if positions:
                        undone[name] = with_passages_undone(before[name], self.parts[name], positions)
                self.event('changes', findings=revised,
                           changes=[{**{key: change[key] for key in ('change', 'part', 'lines')},
                                     **{key: verdict[key] for key in ('sound', 'findings', 'reason')}}
                                    for change, verdict in zip(changes, verdicts['changes'])],
                           answered=verdicts['findings'], undone=sorted(gone))
            elif not changes:
                left += [{'number': number, 'because': NO_CHANGE} for number in revised]
            self.narrow_undo(undone, left)
        if narrow['step'] == 'undo':
            folder = self.out / 'narrow' / 'undone'
            undone = {} if narrow.get('restore_all') else {
                path.stem: read_file(path) for path in sorted(folder.glob('*.tex'))}
            if undone:
                # Settled also when the texts are already back, as in a run that was stopped after it put them back:
                # paper.tex and the PDF are then made from the parts as they stand.
                self.keep(undone)
                if not self.settle(0):
                    # Without the changes that were undone, the others no longer pass: all of them are given up.
                    failed = [item for item in self.open if item['check'] in (MACHINE, TYPESETTING)]
                    self.open = [item for item in self.open if item not in failed]
                    reason = FAILING + ' '.join(str(problem) for item in failed for problem in item['problems'])
                    narrow.update(restore_all=True,
                                  left=kept + [{'number': number, 'because': reason} for number in revised])
                    self.save()
            if narrow.get('restore_all'):
                self.keep({name: before[name] for name in changed()})
                if not self.settle(0):
                    return False
            narrow['step'] = 'done'
            self.save()
        return True

    def narrow_undo(self, texts, left):
        """Record what is to be put back and which findings stay open, before anything is put back.

        The texts are files in <out>/narrow/undone, so that a run that is stopped while it puts them back
        does so again from the same texts; the passages are counted on the parts as they stand now, and a
        part that was put back counts otherwise."""
        folder = self.out / 'narrow' / 'undone'
        if folder.exists():
            shutil.rmtree(folder)  # a text left here would be put back: the step `undo` reads every text of this folder
        folder.mkdir(parents=True)
        for name, text in texts.items():
            if text != self.parts[name]:
                write_text(folder / (name + '.tex'), text)
        self.narrow.update(step='undo', left=left)
        self.save()

    def changes(self, before, spans):
        """The passages in which the parts differ from the text that was read, in the order of the manuscript."""
        first = {name: start for name, start, _ in spans}
        answered = {answer['finding'] for answer in self.narrow['response'] if answer['action'] == 'revised'}
        changes = []
        for name, _, _ in spans:
            if before[name] == self.parts[name]:
                continue
            old, new = part_lines(before[name]), part_lines(self.parts[name])
            for i1, i2, j1, j2 in changed_passages(before[name], self.parts[name]):
                lines = f'after line {first[name] + j1 - 1}' if j1 == j2 \
                    else f'{first[name] + j1} to {first[name] + j2 - 1}' if j2 - j1 > 1 else str(first[name] + j1)
                changes.append({'change': len(changes) + 1, 'part': name, 'lines': lines, 'before': '\n'.join(old[i1:i2]),
                                'after': '\n'.join(new[j1:j2]),
                                'findings': sorted({number for session in self.narrow['sessions'] if name in session['changed']
                                                    for number in session['findings'] if number in answered})})
        return changes

    def read_changes(self, tex, changes):
        """The session that reads the changed passages; its verdicts on the changes and on the findings.

        None when the reading was not made (session): the changes stay in the paper, and the record says that
        nobody read them."""
        notes = {answer['finding']: answer['note'] for answer in self.narrow['response'] if answer['action'] == 'revised'}
        findings = [{'finding': entry['number'], 'check': entry['check'], 'reported': entry['finding'],
                     'repair': notes[entry['number']]} for entry in self.narrow['findings'] if entry['number'] in notes]
        numbers = [entry['finding'] for entry in findings]

        def read(output):
            verdicts = self.load(output / 'verdicts.json')
            judged, answered = verdicts.get('changes'), verdicts.get('findings')
            problems = []
            if not isinstance(judged, list) or [v.get('change') if isinstance(v, dict) else None for v in judged] \
                    != [change['change'] for change in changes] \
                    or not all(type(v.get('change')) is int and isinstance(v.get('sound'), bool)
                               and isinstance(v.get('reason'), str) and (v['sound'] or v['reason'].strip())
                               and isinstance(v.get('findings'), list)
                               and all(type(number) is int and number in numbers for number in v['findings'])
                               for v in judged):
                problems.append('output/verdicts.json: provide one object per change in "changes", in input order. '
                                'Give its "change" number, "sound" as true or false, "findings" as an array of '
                                'finding numbers from changes.json and "reason" as a string. Explain any unsound edit.')
            if not isinstance(answered, list) or [v.get('finding') if isinstance(v, dict) else None for v in answered] \
                    != numbers or not all(type(v.get('finding')) is int and isinstance(v.get('answered'), bool)
                                          and isinstance(v.get('reason', ''), str)
                                          and (v['answered'] or v.get('reason', '').strip()) for v in answered):
                problems.append('output/verdicts.json: provide one object per finding in "findings", in input order. '
                                'Give its "finding" number and "answered" as true or false. If false, explain '
                                'what remains wrong in "reason".')
            if problems:
                raise Unusable(problems)
            return {'changes': [{'change': v['change'], 'sound': v['sound'], 'findings': sorted(set(v['findings'])),
                                 'reason': v['reason'].strip()} for v in judged],
                    'findings': [{'finding': v['finding'], 'answered': v['answered'], 'reason': v.get('reason', '').strip()}
                                 for v in answered]}

        files = {'paper.tex': tex, 'references.bib': self.materials['bibliography'],
                 'changes.json': json.dumps({'findings': findings, 'changes': changes}, ensure_ascii=False, indent=2) + '\n'}
        # Each reading of changes is a check of its own: a later one reads other changes and does not stand for it.
        about = 'changes ' + str(1 + sum(event['event'] in ('changes', 'not done') for event in self.log))
        # A pass that only corrects the LaTeX, as one over lines that are too wide, changes passages for no finding.
        made_for = ('for findings of the ' + ' and of the '.join(sorted({entry['check'] for entry in findings}))
                    if findings else 'solely to correct the LaTeX')
        return self.session('changes', CHANGES_PROMPT.format(reader=method_part(READER_SECTION)), files, read,
                            self.assessor,
                            check={about: f"review of {counted(len(changes), 'passage')} changed "
                                          f'{made_for}. The edits remain in the paper without a verdict'})

    def narrow_end(self, covered=None):
        """Leave in the open list, of the findings that the repair took up, those that stay open, each with the reason.

        `covered` gives, for each section whose running text was compared with the elements once more
        after the repair (cover_again), what that comparison reported. It takes the place of what was
        open about the running text of those sections, since it speaks for their text as it stands
        now. Keep an earlier reason only for a finding that can be matched uniquely."""
        narrow = self.narrow
        left = {entry['number']: entry['because'] for entry in narrow.get('left', [])}
        taken = {(entry['check'], entry['position']): entry['number'] for entry in narrow['findings']}
        if narrow['step'] != 'done':
            # The manuscript was left failing, which the open list says by itself; the findings stay as they were.
            left = {number: left.get(number, 'the repair did not finish') for number in taken.values()}
        coverage = next((item for item in self.open if item['check'] == COVERAGE), None)
        previous = coverage['problems'] if coverage else []
        for item in self.open:
            if any(check == item['check'] for check, _ in taken):
                item['after_repairs'] += 1
                item['problems'] = [
                    problem if (item['check'], position) not in taken
                    else {**problem, 'open_because': left[taken[item['check'], position]]}
                    for position, problem in enumerate(item['problems'])
                    if (item['check'], position) not in taken or taken[item['check'], position] in left]
        if covered:
            home = part_homes(self.plan)

            # A quote can carry several claims. Only a one-to-one match can carry a prior reason.
            # Include answered findings in the old count. Otherwise an identical finding that
            # stayed open could inherit the wrong reason. Entry numbers can shift after a cut.
            def claim(finding):
                return (finding['section'], finding['quote'], finding.get('source'), finding.get('nearest'),
                        finding.get('asserts') or finding.get('difference'))

            fresh = [finding for findings in covered.values() for finding in findings]
            before = Counter(map(claim, previous))
            after = Counter(map(claim, fresh))
            remaining = coverage['problems'] if coverage else []
            reasons = {claim(problem): problem['open_because'] for problem in remaining
                       if 'open_because' in problem and before[claim(problem)] == after[claim(problem)] == 1}
            problems = [problem for problem in remaining
                        if home.get(named_part(self.plan, problem.get('section'))) not in covered] \
                + [{**finding, 'open_because': reasons.get(claim(finding), COVERED_AGAIN)} for finding in fresh]
            self.open = [other for other in self.open if other['check'] != COVERAGE]
            self.open.append({'check': COVERAGE, 'after_repairs': coverage['after_repairs'] if coverage else 0,
                              'problems': problems})
        self.open = [item for item in self.open if item['problems']]
        self.narrow = None
        self.save()
        shutil.rmtree(self.out / 'narrow', ignore_errors=True)

    # -- the findings that a finished run left open ----------------------------------------------------------

    def listed(self):
        """The findings of the open list, in its order, each as (number, check, position in its item, the finding)."""
        found = [(item['check'], position, problem) for item in self.open for position, problem in enumerate(item['problems'])]
        return [(number, *entry) for number, entry in enumerate(found, 1)]

    def listing(self, lines):
        """The open findings for the user: numbered, each with the check it comes from and the place it points to."""
        say = lines.append
        does = {COMPARISON: 'a repair session will review the statement. If the manuscript changes, the command '
                            'requests a reading of the edits and compares all numbered statements again',
                UNCOMPARED: 'the command will request a comparison with the element',
                COVERAGE: 'a repair session will review the passage against the records or supplied quotations. '
                          'It can keep, cut or reword the text, or move a derivation into the proof that uses it. '
                          'Separate sessions read changes and check the running text of changed sections again',
                WIDE: 'with TeX available the command will typeset the paper and attempt repairs for wide lines in '
                      'the parts. It reports wide lines outside the parts, such as in titles or the bibliography'}
        listed = self.listed()
        for item in self.open:
            say('')
            say(f"{item['check']}: {len(item['problems'])} open after {counted(item['after_repairs'], 'repair')}. If you select a finding, "
                f"{does.get(item['check'], 'nothing')}.")
            for number, check, _, problem in listed:
                if check != item['check']:
                    continue
                if isinstance(problem, str):
                    say(f'  {number:3d}. {problem}')
                    continue
                if 'label' in problem:
                    say(f"  {number:3d}. {problem.get('number') or 'the statement'} with \\label{{{problem['label']}}}")
                else:
                    part = named_part(self.plan, problem.get('section'))
                    say(f"  {number:3d}. {collapsed(str(problem.get('where', '')))}"
                        f" [{'part ' + part if part else 'no single section'}]")
                for key in ('quote', 'asserts', 'problem', 'nearest', 'source', 'difference', 'open_because'):
                    if is_text(problem.get(key)):
                        say(f"       {key.replace('_', ' ')}: {collapsed(problem[key])}")
        return lines

    def act(self):
        """Act on the findings that a finished run left open and that the user chose; then the run ends anew.

        The statements that differ and the sentences that no element covers go to a narrow repair, with
        the settling and the reading of its changes (narrow_run). A change to any part calls for a
        comparison of all numbered statements. Otherwise only selected missing comparisons are due:
        a statement that differs then is reported as open and is not repaired in the same pass. Last,
        the running text of every section that the pass changed is compared with the elements once
        more (cover_again), whatever the pass changed it for, so that a pass which ends with nothing
        open leaves a manuscript whose running text was compared as it stands."""
        narrow = self.narrow
        passed = self.narrow_run()
        if passed:
            before = {name: read_file(self.out / 'narrow' / 'before' / (name + '.tex')) for name in self.parts}
            tex, spans, rows = self.assemble()
            rows = [row for row in rows if row['comparison']['verdict'] == 'not compared'
                    and (row['label'] in narrow['uncompared'] or before != self.parts)]
            if rows:
                self.compare_rows(rows, tex, spans)
        # Carry a previous reason forward only if the current comparison still reports the same difference.
        _, _, rows = self.assemble()
        reasons = {entry['number']: entry['because'] for entry in narrow.get('left', [])}
        taken = {entry['finding']['label']: reasons.get(entry['number']) for entry in narrow['findings']
                 if entry['check'] == COMPARISON}
        item = next((item for item in self.open if item['check'] == COMPARISON), None)
        known = {problem['label']: problem for problem in item['problems']} if item else {}
        differing = []
        for row in rows:
            if row['comparison']['verdict'] != 'differs':
                continue
            label, difference = row['label'], row['comparison']['difference']
            if label in known and label not in taken and known[label]['difference'] == difference:
                differing.append(known[label])
            else:
                # A statement that was chosen because its present text had no verdict was changed before this pass.
                reason = taken.get(label) or (DIFFERS_LATE if label in narrow['uncompared'] else DIFFERS_NOW)
                differing.append({'label': label, 'difference': difference, 'open_because': reason})
        if item:
            item.update(after_repairs=item['after_repairs'] + bool(taken), problems=differing)
        elif differing:
            self.open.append({'check': COMPARISON, 'after_repairs': 0, 'problems': differing})
        narrow['findings'] = [entry for entry in narrow['findings'] if entry['check'] != COMPARISON]
        self.narrow_end(self.cover_again() if passed else None)
        if passed:
            self.place()  # where the elements without a number stand, for the text as this pass left it

    # -- what the bounded repairs left open, closed without a person -------------------------------------

    def close(self):
        """Close what a run that came to its end left open, by means that are certain to end; False as narrow_run.

        A run leaves open what its bounded repairs did not settle, and a person can act on that with
        --open-findings. A caller that has nobody to ask calls this instead. Nothing in it is repeated:

          statements  request missing comparisons. Restate each differing statement once and
                      compare all numbered statements in the revised manuscript (restate).
          text        remove checks each finding about an unsupported claim or attribution. A quoted
                      display can stay in its proof if all references from outside that proof go.
                      Deletion alone does not trigger a new reading of the running text.
          last        compare any numbered statements without a current verdict after edits to
                      the manuscript. Record remaining differences and wide lines. The
                      running text of every section that a repair of the LaTeX changed during the
                      pass is compared with the elements, once (cover_repaired). Findings from that
                      comparison are recorded without another repair.

        The last end event records each running-text finding under closed, with its quote and
        the nearest element or cited work. A removed row describes the removal step. A later
        repair can bring the quote back. An uncovered row records a finding after a late repair.
        The same list records each restatement with its earlier and later text, the difference and
        the subsequent verdict, along with any late statement differences and lines still too wide.
        A statement is restated once in a run.
        The open list is then empty, unless the manuscript is left failing its machine checks or its
        typesetting."""
        tex, spans, rows = self.assemble()
        fresh = [row for row in rows if row['comparison']['verdict'] == 'not compared']
        if fresh:
            self.compare_rows(fresh, tex, spans, record=self.record_differences)
            _, _, rows = self.assemble()
        # A restatement is recorded before its text is in place (restate). One whose statement still has the text it had
        # before was not made: the pass that recorded it was stopped between the two. Its record goes, so that the
        # statement is restated by this pass.
        texts = {row['label']: row['paper_statement'] for row in rows}
        self.closed = [entry for entry in self.closed
                       if entry['kind'] != 'restated' or texts.get(entry['label']) != entry['before']]
        before = {entry['label'] for entry in self.closed if entry['kind'] == 'restated'}
        differing = [row for row in rows if row['comparison']['verdict'] == 'differs' and row['label'] not in before]
        if differing and not self.restate(differing):
            return False
        item = next((item for item in self.open if item['check'] == COVERAGE), None)
        if item:
            removed = self.remove(item['problems'])
            if removed is None:
                return False
            with self.lock:
                self.closed += removed
                self.open = [other for other in self.open if other['check'] != COVERAGE]
                self.save()
        tex, spans, rows = self.assemble()
        # One whose comparison was not made in this pass (session) is recorded as such and is not tried once more.
        late = [row for row in rows
                if row['comparison']['verdict'] == 'not compared' and 'not_done' not in row['comparison']]
        if late:
            self.compare_rows(late, tex, spans, record=self.record_differences)
            _, _, rows = self.assemble()
        # A corrected definition can change an untouched theorem. Use the same final
        # comparisons as correspondence.json, including those saved before a restart.
        self.closed = [entry for entry in self.closed if entry['kind'] != 'differs']
        restated = {entry['label']: entry for entry in self.closed if entry['kind'] == 'restated'}
        for row in rows:
            label, comparison = row['label'], row['comparison']
            if label in restated:
                restated[label].update(after=row['paper_statement'], verdict=comparison['verdict'],
                                       difference_after=comparison.get('difference', ''))
            elif comparison['verdict'] == 'differs':
                self.closed.append({'kind': 'differs', 'label': label, 'number': row['number'],
                                    'element': row['element'], 'difference': comparison['difference']})
        wide = next((item for item in self.open if item['check'] == WIDE), None)
        # The lines that are too wide now take the place of those that the list already holds: a pass that was stopped
        # after it had recorded them, in the check of the places, is made again on a manuscript that was settled anew.
        self.closed = [entry for entry in self.closed if entry['kind'] != 'wide'] \
            + [{'kind': 'wide', 'problem': problem} for problem in (wide['problems'] if wide else [])]
        self.open = [item for item in self.open if item['check'] not in (COMPARISON, UNCOMPARED, WIDE)]
        self.save()
        self.cover_repaired()  # what a repair of the LaTeX wrote during this pass, compared with the elements once
        self.place()  # where the elements without a number stand, for the text as this pass left it
        self.assemble()
        return True

    def restate(self, rows):
        """One session restates numbered statements as their elements say them; False when that leaves the manuscript failing.

        The session has, for each statement, the statement of its element in words and in Lean and the
        difference that the comparison found. It changes these statements and their proofs and nothing
        else. The script checks that the listed statements change and that other statements and
        running prose stay the same. A proof edit can put a new display in scope for coverage.
        Each restatement is entered in `closed` before the parts are replaced, with
        the text before and the difference; `close` adds the text and the verdict after. The
        manuscript is then checked by machine and typeset. Compare all numbered statements
        without a current verdict, including ones outside the editor's assignment."""
        tex, spans, _ = self.assemble()
        labels = [row['label'] for row in rows]
        stated = lambda parts: {found['label']: found['text'] for found in found_statements(self.plan, parts)
                                if found['label']}
        prose = lambda sections: [entry['text'] for entries in sections.values()
                                  for entry in entries if entry['kind'] == 'running text']
        old, before = stated(self.parts), running_text(self.plan, self.parts, spans)

        def read(output):
            parts = written_parts(output, self.parts)
            new = {**self.parts, **parts}
            now = stated(new)
            problems = [f'The statement with \\label{{{label}}} is unchanged. Restate it to match its declaration.'
                        for label in labels if now.get(label) == old.get(label)]
            problems += [f'Restore the missing numbered statement with \\label{{{label}}}.'
                         for label in old if label not in now]
            problems += [f'The statement with \\label{{{label}}} changed. Restore it because statements.json does not list it.'
                         for label in old if label not in labels and label in now and now[label] != old[label]]
            after = running_text(self.plan, new, spans)
            if prose(after) != prose(before):
                problems.append('Restore the text outside numbered statements and proofs. Change only the listed '
                                'statements and their proofs.')
            if problems:
                raise Unusable(problems)
            due = self.new_displays(before, after)
            if due:
                self.event('coverage due', changed=sorted(due))
            return {name: content for name, content in parts.items() if content != self.parts[name]}

        entries = [{**{key: row[key] for key in ('label', 'number', 'element', 'record_statement', 'lean_statement',
                                                 'paper_statement')}, 'difference': row['comparison']['difference']}
                   for row in rows]
        files = {'paper-method.md': method_sections('The reader', 'When one element can replace another',
                                                    'Matching a numbered statement to its declaration',
                                                    'Results from the literature', 'Presenting the mathematics without the software',
                                                    'Explaining the argument', 'Writing a section or abstract in LaTeX'),
                 'paper.tex': tex,
                 'statements.json': json.dumps(entries, ensure_ascii=False, indent=2) + '\n',
                 'records.md': render_records(self.materials, {row['element'] for row in rows}, self.layout),
                 **{name: content for name, content in self.records().items() if name.startswith('elements')},
                 **{f'parts/{name}.tex': content for name, content in self.parts.items()}}
        changed = self.session('restate', RESTATE_PROMPT.format(spans=part_spans(spans)), files, read, self.writer,
                               attempts=CLOSING_ATTEMPTS)
        with self.lock:
            # Recorded before the parts are replaced, so that a pass stopped after this still says which statements
            # were restated, from which text and for which difference.
            self.closed += [{'kind': 'restated', 'label': row['label'], 'number': row['number'], 'element': row['element'],
                             'before': row['paper_statement'], 'difference': row['comparison']['difference'],
                             'after': '', 'verdict': 'not compared', 'difference_after': ''} for row in rows]
            self.save()
            self.keep(changed)
        self.event('restated', statements=labels, changed=sorted(changed))
        if not self.settle():
            return False
        tex, spans, after = self.assemble()
        again = [row for row in after if row['comparison']['verdict'] == 'not compared']
        if again:
            self.compare_rows(again, tex, spans, record=self.record_differences)
        return True

    def remove(self, problems):
        """Return one row per finding, or None if the edited manuscript fails to settle.

        Look for each quote across the whole input to the running-text comparison, ignoring
        whitespace differences. A quote already absent on resumption needs no edit. A display
        can drop out of this input when its last outside reference goes. The log's passages
        field preserves the original quotes, including repeats, without identifying the edits.

        Before settling, check that the quotes are absent, numbered statements retain their
        labels, order and text, and each changed passage is shorter after whitespace normalization.
        These checks cannot establish that the editor made only deletions."""
        tex, spans, _ = self.assemble()
        compared = lambda parts: collapsed(' '.join(entry['text'] for entries in
                                                    running_text(self.plan, parts, spans).values() for entry in entries))
        stated = lambda parts: [(found['label'], found['text']) for found in found_statements(self.plan, parts)]
        standing, old = compared(self.parts), stated(self.parts)
        present = [problem for problem in problems if collapsed(problem['quote']) in standing]
        changed = {}
        if present:
            def read(output):
                parts = {name: content for name, content in written_parts(output, self.parts).items()
                         if content != self.parts[name]}
                new = {**self.parts, **parts}
                found = compared(new)
                faults = [f'The quote for finding {number} in removals.json still occurs in the text checked for '
                          'unsupported claims. Check for repeated wording and outside references to proof formulas.'
                          for number, problem in enumerate(present, 1)
                          if collapsed(problem['quote']) in found]
                if stated(new) != old:
                    faults.append('A numbered statement changed, moved or disappeared. Leave every numbered statement '
                                  'exactly as it is')
                for name in parts:
                    was, has = part_lines(self.parts[name]), part_lines(new[name])
                    for i1, i2, j1, j2 in changed_passages(self.parts[name], new[name]):
                        earlier, later = collapsed(' '.join(was[i1:i2])), collapsed(' '.join(has[j1:j2]))
                        if later != earlier and len(later) >= len(earlier):
                            faults.append(f'A changed passage in parts/{name}.tex is not shorter than it was '
                                          'after normalizing whitespace. Check this passage: ' + shortened(later, 200))
                if not parts:
                    faults.append('The task requires an edit, but no part was changed. Write each revised part in full to '
                                  'output/<name>.tex using the same name as in parts/.')
                if faults:
                    raise Unusable(faults)
                return parts

            removals = [{'number': number, 'part': named_part(self.plan, problem.get('section')),
                         **{key: problem.get(key, '') for key in ('where', 'quote', 'asserts', 'nearest')}}
                        for number, problem in enumerate(present, 1)]
            files = {'paper.tex': tex, 'removals.json': json.dumps(removals, ensure_ascii=False, indent=2) + '\n',
                     **{f'parts/{name}.tex': content for name, content in self.parts.items()}}
            changed = self.session('remove', REMOVE_PROMPT.format(spans=part_spans(spans)), files, read, self.writer,
                                   attempts=CLOSING_ATTEMPTS)
            self.keep(changed)
        self.event('removed', passages=[problem['quote'] for problem in problems], changed=sorted(changed))
        if changed and not self.settle():
            return None
        return [{'kind': 'removed', **{key: problem.get(key, '') for key in ('where', 'section', 'quote', 'asserts',
                                                                           'nearest', 'difference')},
                 **({'source': problem['source']} if 'source' in problem else {})}  # a sentence about a cited work
                for problem in problems]

    # -- a run that is continued, and a run that is only looked at ----------------------------------------

    def recorded_draft(self):
        """The draft that a run from a draft (--from-draft) recorded in <out> when it began; None for any other run.

        The materials of such a run hold the declarations that closed a gap of this draft, so every
        later reading of the materials takes them from here and not from the folder the draft came from."""
        begun = next((event for event in self.log if event['event'] == 'materials'), {})
        path = self.out / 'draft.json'
        return read_json(path) if begun.get('from_draft') and path.is_file() else None

    def further(self, model):
        """The declarations named as closing draft requests, for consideration by extract."""
        return closing(self.sketched, model) if self.sketched else []

    def take_up(self):
        """What <out> holds of a run that was stopped: the plan with its account, the parts, the state of the stages."""
        out = self.out
        state = read_json(out / 'state.json') if (out / 'state.json').is_file() else {}
        step = (state.get('resolve') or {}).get('step')
        if step in ('place', 'undo') and not self.dry:
            # The run was stopped while the parts and the plan of the stage `resolve` were put in place, or while
            # those that they had replaced were put back.
            self.place_resolution(self.out / 'resolve' / 'before' if step == 'undo' else None)
        held = sorted(path.stem for path in (out / 'parts').glob('*.tex')) if (out / 'parts').is_dir() else []
        study = read_file(out / 'study.md') if (out / 'study.md').is_file() else ''
        if (out / 'plan.json').is_file() and study.strip():
            plan = read_json(out / 'plan.json')
            problems = check_plan(self.materials, plan, self.keys(), prior=plan)
            if not problems:
                self.take_plan(plan, study)
            elif held:
                raise Stop(f'{out / "plan.json"} failed validation. Some parts already use this plan, so the run '
                           'cannot resume. Start in a new folder. Problems: ' + '; '.join(problems))
        elif held:
            raise Stop(f'{out} contains manuscript parts without a usable plan.json and study.md. '
                       'This run cannot resume. Start in a new folder.')
        if self.plan is None:
            return
        sections = self.plan['sections']
        self.parts.update(written_parts(out / 'parts', ['abstract'] + [section['id'] for section in sections]))
        if not self.written(sections[0]):  # the introduction and the abstract are written by one session, or not at all
            for name in ('abstract', sections[0]['id']):
                self.parts.pop(name, None)
        if state:
            self.readings = state['readings']
            # The stages are complete for the parts that were all written. When a section is still to be written,
            # nothing that was read or compared holds for the manuscript that will come of it.
            if all(self.written(section) for section in sections):
                self.done, self.open, self.rewritten, self.compared = (state[key] for key in ('done', 'open', 'rewritten', 'compared'))
                self.narrow, self.kept, self.resolving = state['narrow'], state['kept'], state['resolve']
                self.closed, self.placed = state['closed'], state['placed']

    def preview(self, lines, draft=False):
        """What the run would do next and what its sessions would be given, without launching one or writing a file.

        With `draft` the run makes the draft of a paper (draft): its sections are sketched, and none is written."""
        say = lines.append
        if self.plan is None:
            files = self.planning_kit()
            under = lambda folder: (lambda name: name.startswith(folder))
            say('The next session plans the paper. Input sizes in bytes:')
            for words, wanted in (
                    ('materials-digest.md, which it reads in full', lambda name: name == 'materials-digest.md'),
                    ('paper-method.md', lambda name: name == 'paper-method.md'),
                    ('exemplars.md, the list of the collection', lambda name: name == 'exemplars.md'),
                    (f"exemplars/, total size of available copies in the collection of "
                     f"{sum(map(under('exemplars/'), files))} papers. The planner reads {CHOSEN_PAPERS} in full",
                     under('exemplars/')),
                    (f"elements/, {counted(sum(map(under('elements/'), files)), 'record')}, available for the planner to consult",
                     under('elements/'))):
                say(f'  {size(files, wanted):9d}  {words}')
            say(f"The plan supplies a brief for each section. The next step is {'sketching' if draft else 'writing'} the sections.")
        else:
            sections = self.plan['sections']
            say(f"The plan passes the structural checks: {counted(len(sections), 'section')}, "
                f"{counted(len(self.plan['statements']), 'numbered statement')}, "
                f"{counted(len(self.plan['notation']), 'entry', 'entries')} of notation.")
            if draft:
                # A draft has no parts. Its sections are sketched side by side, and a sketch that was accepted is kept
                # in <out>/sketch (sketch_section), so the sessions that are left are those of the other sections.
                todo = [section['id'] for section in sections
                        if not (self.out / 'sketch' / (section['id'] + '.json')).is_file()]
                if not todo:
                    say('Every section is sketched. The command would finish any outstanding comparisons '
                        'with the library and write draft.json.')
                    return lines
                say(f'Sections that are still to be sketched, up to {self.parallel} at a time: ' + ', '.join(todo) + '.')
            else:
                todo = [section['id'] for section in sections if not self.written(section)]
                say('Parts that are written: ' + (', '.join(name for name in self.parts) or 'none') + '.')
                if todo:
                    say('Sections still to write, ' + ('starting with the introduction, then '
                                                                     if todo[0] == sections[0]['id'] and len(todo) > 1 else '')
                        + f'up to {self.parallel} at a time: ' + ', '.join(todo) + '.')
                elif self.narrow is not None:
                    # A comparison follows the four steps in a pass over open findings (act) and in the repair of the
                    # stage `coverage` (cover). The repairs after the last readings end with the step `undo`.
                    compares = bool(self.narrow.get('pass')) or self.narrowing(COVERAGE)
                    step = self.narrow['step']
                    at = (f'at the step "{step}"' if step != 'done' else 'at the step "compare"' if compares
                          else 'after the step "undo"')
                    say('Every section is written. The run paused during a narrow repair of '
                        f"{counted(len(self.narrow['findings']), 'finding')}, {at}. "
                        + ('Resuming finishes this pass.' if self.narrow.get('pass')
                           else 'Resuming finishes the repair and continues with the remaining stages.'))
                elif self.resolving is not None:
                    step = self.resolving['step']
                    say(f'Every section is written. The resolution editor returned the revisions. The run paused '
                        f'at step "{step}" of resolve. Resuming continues from there without repeating the editorial '
                        'session, then runs the remaining stages.')
                else:
                    done = [name for name, _ in STAGES if self.done.get(name)]
                    say('Every section is written. The command would assemble and check the manuscript, typeset it '
                        'if TeX is available, then run the remaining stages.'
                        + (' Stages already complete: ' + ', '.join(done) + '.' if done else ''))
            say(f"Inputs for {'sketching' if draft else 'writing or repairing'} each section, excluding prompts, "
                'session metadata, finished parts, the manuscript and findings.')
            say('Each brief gives the writer a section plan and the mathematical records for that section. '
                'The full and summaries columns count complete and abbreviated records in the brief. '
                'The other size columns show bytes. For total input size, add read and beside.')
            say('The read column already includes brief and papers. It also counts the method, the study and, '
                'for the introduction, root.md. The beside column counts plan.json, references.bib, elements.md '
                'and elements/ for consultation. Later writers must read the proposition in root.md, but only '
                'that passage is required. For those sections the table counts root.md once, in full, under beside.')
            say(f"  {'section':14s} {'brief':>8s} {'full':>8s} {'summaries':>12s} {'papers':>8s} {'read':>8s} {'beside':>8s}")
            for number, section in enumerate(sections):
                if draft and section['id'] not in todo:
                    continue  # its sketch is kept, so no session is launched for it
                files = self.kit(section)
                aside = lambda name: (name.startswith('elements') or name in ('plan.json', 'references.bib')
                                      or (name == 'root.md' and number > 0))
                say(f"  {section['id']:14s} {size(files, lambda name: name == 'brief.md'):8d} {len(self.layout.full[section['id']]):8d} "
                    f"{len(self.layout.cited[section['id']]):12d} {size(files, lambda name: name.startswith('exemplars/')):8d} "
                    f"{size(files, lambda name: not aside(name)):8d} {size(files, aside):8d}")
        return lines


@contextmanager
def stops_recorded(run):
    """The work of a run that is begun or taken up: when it stops, the log receives the `end` event of a run that
    failed, and the stop goes on to the caller."""
    try:
        yield
    except Stop as exc:
        run.event('end', status='failed', error=str(exc))
        raise


def produce(instance, out, tex=None, choice=None, parallel=PARALLEL, resume=False, dry=False,
            draft=False, from_draft=None, title_page=None, gate=None, main=None, keep_title=False):
    """The whole command for a new paper, or with `resume` for one whose run was stopped; returns the exit code.

    With `dry` it makes every check that comes before the first session, launches nothing and writes
    nothing, and prints what the run would do next. With `draft` it plans the paper, makes its draft
    and ends (Paper.draft). `from_draft` is the folder of such a draft, from which the paper is then
    written without a new planning of it (Paper.plan_from_draft). A run that is continued is the kind
    of run it was begun as, whether or not these are given again. `title_page` is the file that names
    the authors, and `gate` a semaphore that bounds the sessions of this run together with those of
    whoever shares it (Sessions).

    `main` names the theorem that the paper is built around when that is not the declaration that
    settles the root (extract). A run records it in its materials and a draft in draft.json. A run that
    is continued, and a paper that is written from a draft, take the main result from that record;
    when `main` is given to them as well it has to name the same element, and the command refuses
    another. Without `main`, and when it names the settling declaration, a new run is what it is
    without this parameter.

    `keep_title` is given by a caller that has fixed the title of the paper outside the run. The
    finalize pipeline is such a caller when it has the paper written from its draft: its freeze wrote
    the title of the draft into lean/formalization.yaml, which no later step changes. The title then
    stays as it is in the plan with which the run begins, that of the draft or that of the planning
    session. Two sessions return a plan after that: the one that repairs the plan of a draft, and the
    resolving session. A plan that either returns with another title is sent back with the reason
    (TITLE_KEPT), and the resolving session is told that the title stays and why (RESOLVE_TITLE_KEPT).
    The `materials` event records that the run keeps its title, so a run that is continued keeps it
    whether or not this is given again. No option of the command line sets it: in a run that the
    command line starts, those sessions may change the title."""
    out = Path(out)
    if draft and from_draft:
        raise Stop('Choose one mode. Use --draft to prepare a draft or --from-draft to write the paper from one.')
    if resume:
        if not (out / 'materials.json').is_file():
            raise Stop(f'{out} holds no run of this command to continue: it has no materials.json')
    elif out.exists() and any(out.iterdir()):
        raise Stop(f'{out} is not empty; give a new folder to --out, or --resume to continue the run it holds, or '
                   '--typeset-only to typeset the manuscript it holds')
    model, stamp = paper_model(instance)
    settling_proof(model)  # refuses before anything is written
    chosen = chosen_main(model, main)  # and so does a main result that is no settled formal theorem
    authors = read_title_page(title_page) if title_page else None  # a file that cannot be used stops the run here
    codes = read_classification(title_page) if title_page else []
    given = read_draft(from_draft) if from_draft and not resume else None  # and so does a folder that holds no draft
    run = Paper(instance, out, tex, choice or {}, parallel, dry, gate)
    # A paper that is written from a draft has among its materials the declarations that closed a gap of the
    # draft. A run that is continued takes them from the draft it recorded when it began, so that the materials
    # are those of materials.json whatever has become of the folder the draft came from.
    run.sketched = given[2] if given else run.recorded_draft() if resume else None
    # The main result that a run is made around is recorded: by a run in its materials, by a draft in draft.json.
    # A run that is continued and a paper that is written from a draft take it from that record. Given again,
    # it has to be the same, because everything that exists so far was made around the recorded one.
    if resume or run.sketched is not None:
        stored = read_json(out / 'materials.json') if resume else {}
        recorded = (stored['main'] if 'settles' in stored else None) if resume else run.sketched.get('main')
        if main is not None and chosen != recorded:
            raise Stop((f'The run in {out}' if resume else f'The draft in {from_draft}') + ' used '
                       + (f'{recorded}' if recorded else 'the declaration that settles the root')
                       + f' as its main result. The option --main {main} conflicts with that choice. Omit --main or specify the same result.')
        chosen = recorded
    materials = paper_materials(instance, model, stamp, run.further(model), chosen)
    if resume:
        # A run that wrote its manuscript and ended with it failing the machine checks or the typesetting is
        # continued like one that was stopped: the manuscript is settled anew, and the stages that are left
        # are made (Paper.after_writing).
        ended = last_end(run.log)
        if ended is not None and not left_failing(written_end(run.log)):
            raise Stop(f"The run in {out} finished ({ended['status']}). There is nothing to resume. "
                       + ('The folder contains draft.json, plan.json and study.md.' if ended['status'] == 'draft'
                          else 'A later pass failed machine checks or typesetting after repairs. ' + RETRY_TYPESETTING
                          if left_failing(ended)
                          else 'Use --open-findings to address the outstanding findings or --typeset-only to '
                               'typeset the manuscript.' if ended['status'] == 'open_findings'
                          else 'Use --typeset-only to typeset the manuscript.'))
        # The run is continued as what it was begun as, which its first event says.
        begun = next((event for event in run.log if event['event'] == 'materials'), {})
        if (draft and not begun.get('draft')) or (from_draft and not begun.get('from_draft')):
            raise Stop(f'the run in {out} was not begun with ' + ('--draft' if draft else '--from-draft')
                       + '; continue it with --resume alone')
        draft, from_draft = bool(begun.get('draft')), from_draft or begun.get('from_draft')
        keep_title = keep_title or bool(begun.get('keep_title'))
        run.materials = stored
        same_canon(out, run.materials, materials, 'the run cannot be continued')
    if dry:
        # A dry run lists missing papers without fetching them.
        (manifest, papers, wrong), fetched = unfetched_collection(), None
    else:
        manifest, papers, fetched = load_collection()
    run.collection, run.papers = manifest, papers
    said = ['Dry run: no session is launched and nothing is written.'] if dry else []
    if dry and wrong:
        said.append('The byte counts exclude the contents of missing or mismatched articles.')
        said.append('Production would fetch these missing or mismatched articles: '
                    + ', '.join(wrong) + '.')
    if resume:
        run.take_up()
        said.append(f"The required library data match the saved materials.json: {counted(len(run.materials['elements']), 'element')}.")
        said += chosen_said(run.materials)
        run.event('resume', plan=run.plan is not None, parts=list(run.parts), done=dict(run.done), parallel=run.parallel)
    else:
        run.materials = materials
        said.append(f"The materials contain {counted(len(materials['elements']), 'element')}.")
        said += chosen_said(materials)
        lost = sorted({e['source'] for e in materials['elements'] if e['source']} - set(materials['bibliography_keys']))
        if not dry:
            run.out.mkdir(parents=True, exist_ok=True)
            write_text(run.out / 'materials.md', render_materials(run.materials))
            if run.sketched:
                write_json(run.out / 'draft.json', run.sketched)  # beside the materials that were taken with it
        run.event('materials', root=run.materials['root']['name'], state=run.materials['root']['state'],
                  settled_by=settling(run.materials), elements=[e['name'] for e in run.materials['elements']],
                  **({'main': run.materials['main']} if 'settles' in run.materials else {}),
                  tex=run.recipe[0] if run.recipe else None, parallel=run.parallel,
                  warnings=[f'the source {key} of an element is not in bibliography.bib' for key in lost],
                  **({'draft': True} if draft else {}),
                  **({'keep_title': True} if keep_title else {}),
                  **({'from_draft': str(Path(from_draft).resolve()), 'further': run.materials.get('further', [])}
                     if from_draft else {}))
        run.event('collection', folder=str(EXEMPLARS), papers=[entry['key'] for entry in manifest], fetched=fetched)
    run.keep_title = bool(keep_title)
    if authors is not None:
        run.authors, run.codes = authors, codes
        if not dry:
            write_json(run.out / 'title-page.json', {'authors': authors, **({'msc2020': codes} if codes else {})})
    if not resume and not dry:
        # --resume, and a caller that continues a run by itself (finalize.Run.paper_run), know a run by this file, and
        # read what kind of run it is and what it was given from the `materials` event and the files written above.
        # So a new run writes this file after all of them: a run that was cut before this line is no run to continue.
        write_json(run.out / 'materials.json', run.materials)
    if dry:
        if draft:
            said.append('Omit --dry-run to produce the draft. The command compares each proposed statement and '
                        'each formula tied to an element with the library, then writes draft.json.')
        if from_draft and run.plan is None:
            said.append(f'Checking the plan from {from_draft} against the current materials.')
            plan, study, _ = given or read_draft(from_draft)
            carried, _ = carried_plan(run.materials, plan, run.sketched)
            problems = check_plan(run.materials, carried, run.keys(), prior=plan)
            if problems:
                said.append('The next session would repair the adapted plan using the draft, the study, the '
                            'digest and records, the method and the following problems. It receives no articles from the exemplar collection.')
                depmap.say('\n'.join(said + ['- ' + problem for problem in problems]))
                return 0
            run.take_plan(carried, study)
        depmap.say('\n'.join(run.preview(said, draft)))  # names of elements and the folder of a draft, as in Paper.finish
        return 0
    with stops_recorded(run):
        if run.narrow is not None and run.narrow.get('pass'):
            run.act()  # the run had come to its end and was stopped while it acted on findings it had left open
        else:
            if run.plan is None:
                if from_draft:
                    run.plan_from_draft(given or read_draft(from_draft))
                else:
                    run.make_plan(draft)
            if draft:
                return run.draft()
            run.write_parts()
            run.after_writing()
    return run.finish()


def chosen_said(materials):
    """What the command says of a main result that is not the declaration that settles the root; nothing otherwise."""
    return [f"The main result of the paper is {materials['main']}; the declaration that settles the root is "
            f"{materials['settles']}."] if 'settles' in materials else []


def ended_run(instance, out, tex, choice, parallel, dry, gate):
    """A run that came to its end with findings left open, loaded to be acted on: the run and its `end` event.

    The run has the open list of that event, its plan and its parts, and the materials it was made
    from. Stop when the folder holds no such run, when it ended with its manuscript failing, and
    when the canon is no longer what the run began with."""
    out = Path(out)
    if not all((out / name).is_file() for name in ('materials.json', 'plan.json', 'state.json', 'log.json')):
        raise Stop(f'{out} lacks files required for a finished run. Check materials.json, plan.json, state.json and log.json.')
    run = Paper(instance, out, tex, choice or {}, parallel, dry, gate)
    ended = last_end(run.log)
    if ended is None:
        raise Stop(f'The last pass in {out} has no final list of findings. Its log.json must end with an end '
                   'event whose status differs from failed. Wait for a running command to finish. For an interrupted '
                   'or failed run, address the cause and continue with --resume.')
    left = json.loads(json.dumps(ended['open']))
    if left_failing(ended) and left_failing(written_end(run.log)):
        raise Stop(f'The writing run in {out} failed machine checks or typesetting. ' + RETRY_WRITING)
    if left_failing(ended):
        raise Stop(f'A later pass on the finished manuscript in {out} failed machine checks or typesetting '
                   'after repairs. ' + RETRY_TYPESETTING)
    if not left:
        raise Stop(f"The run in {out} finished ({ended['status']}) with no open findings.")
    model, stamp = paper_model(instance)
    settling_proof(model)
    run.materials = read_json(out / 'materials.json')
    run.sketched = run.recorded_draft()
    # The materials are taken as the run took them: with the declarations of its draft, around its main result.
    fresh = paper_materials(instance, model, stamp, run.further(model),
                            run.materials['main'] if 'settles' in run.materials else None)
    same_canon(out, run.materials, fresh, 'its open findings cannot be repaired from the records as they are now')
    run.collection, run.papers, _ = unfetched_collection() if dry else load_collection()
    run.take_up()
    if run.plan is None or not all(run.written(section) for section in run.plan['sections']):
        raise Stop(f'{out} does not hold the plan and every part of the manuscript whose findings its log lists')
    run.open = left
    return run, ended


def act_on_open(instance, out, tex=None, choice=None, parallel=PARALLEL, numbers='all', dry=False):
    """List or address open findings from the last end event. Return the exit code.

    Both modes require an empty result from changed_materials and no open machine check or
    typesetting failure (ended_run). With `dry`, list findings by number. Otherwise act on the
    selection or all findings (Paper.act). Changes can affect unselected findings too.
    An interrupted pass continues with --resume."""
    run, ended = ended_run(instance, out, tex, choice, parallel, dry, None)
    listed = run.listed()
    if dry:
        # A finding quotes texts of sessions, and output that is redirected is encoded as the system's locale has it.
        # A character that encoding lacks is printed as an escape instead of ending the command (depmap.say).
        depmap.say('\n'.join(run.listing([
            'Dry run: no session is launched and nothing is written.',
            f"The run in {out} finished ({ended['status']}) with {counted(len(listed), 'open finding')}. "
            'Use --open-findings to address them all or select numbers from this list, as in --open-findings 2,5-7. '
            'Checking revised sections or typesetting the manuscript can affect other findings too.'])))
        return 0
    chosen = set(chosen_numbers(numbers, len(listed)))
    run.event('open findings', chosen=sorted(chosen), listed=len(listed), parallel=run.parallel)
    run.narrow_begin(chosen=[(number, check, position) for number, check, position, _ in listed
                             if number in chosen and check in (COMPARISON, COVERAGE)],
                     **{'pass': True, 'typeset': any(number in chosen and check == WIDE for number, check, _, _ in listed),
                        'uncompared': [problem['label'] for number, check, _, problem in listed
                                       if number in chosen and check == UNCOMPARED]})
    with stops_recorded(run):
        run.act()
    return run.finish(recheck=False)


def last_end(log):
    """The `end` event with which the run of a log came to its end, or None when the run did not.

    A run came to its end when the last event of its log is an `end` whose status is not `failed`. The log
    of a run that was stopped ends with another event, and that of a run that failed with an `end` of that
    status. --resume, --open-findings and the finalize pipeline (finalize.Run.paper_run) decide by this
    rule what to do with the run that a folder holds."""
    return log[-1] if log and log[-1].get('event') == 'end' and log[-1].get('status') != 'failed' else None


def written_end(log):
    """The `end` event of the run that wrote the manuscript of a log, or None when that run has not come to its end.

    It is the last `end` that is not a failure before the first pass over the finished manuscript
    (--open-findings, --typeset-only, the closing pass). Such a pass begins with an event of its own
    and ends the run anew, with an `end` event of its own. A run that was stopped and continued has
    its failures before this event. So has a run that ended with its manuscript failing
    (left_failing) and was continued from there: the `end` that left the manuscript failing stands
    before the one with which the continued run came to its end."""
    ended = None
    for event in log:
        if event.get('event') in ('open findings', 'closing', 'typeset only'):
            break
        if event.get('event') == 'end' and event.get('status') != 'failed':
            ended = event
    return ended


def left_failing(ended):
    """Whether an `end` event lists the machine checks or the typesetting as open after their repairs.

    For the writing run (written_end), --resume retries the checks and runs any remaining stages
    (produce). For a later pass, --typeset-only can repeat the checks and typesetting. Earlier
    verdicts may be out of date."""
    return any(item['check'] in (MACHINE, TYPESETTING) for item in ended.get('open') or [])


def typeset_untried(log):
    """Whether a pass over a finished manuscript left it failing and typeset_only has not been tried on it since.

    The machine checks or the typesetting can stay open (left_failing) in three places: in the run that
    wrote the manuscript, in a pass over the finished manuscript that changed it for what was open
    (--open-findings, the closing pass), and in a pass that only made them again (typeset_only). This
    is true in the second. The original run reached the readings, so typeset_only can take the
    manuscript up. A caller that conducts a run with nobody to ask (finalize.Run.paper_run) then calls
    typeset_only, once: after a pass of typeset_only that failed as well, this is false, as it is for a
    manuscript that failed in the run that wrote it.

    The log says which pass ended the run last. A pass begins after an `end` event that is not a
    failure and ends the run anew with one of its own (written_end), and typeset_only begins its pass
    with a `typeset only` event. A pass that was stopped and continued with --resume has that event
    before its `resume`, between the same two ends."""
    ended = last_end(log)
    if ended is None or not left_failing(ended) or left_failing(written_end(log)):
        return False
    # The run that wrote the manuscript did not leave it failing, so its `end` stands before the last one.
    before = max(number for number, event in enumerate(log[:-1])
                 if event.get('event') == 'end' and event.get('status') != 'failed')
    return not any(event.get('event') == 'typeset only' for event in log[before:])


def close_open(instance, out, tex=None, choice=None, parallel=PARALLEL, gate=None):
    """Take up a run that came to its end with findings left open, and close them without a person; the exit code.

    Paper.close handles differing numbered statements by restatement and running-text findings
    by removing unsupported claims or outside uses of proof formulas. The run ends anew and its end event
    carries what was done under `closed`. The exit code is 2 only when the open list is not empty
    after that (Paper.close): the manuscript is left failing its machine checks or its typesetting.
    A caller that conducts a run with nobody to ask uses this where a person would use
    --open-findings. A pass that was stopped is taken up by --resume, which ends the run with what
    is still open, and then by this function again."""
    run, _ = ended_run(instance, out, tex, choice, parallel, False, gate)
    run.event('closing', open=[{'check': item['check'], 'problems': len(item['problems'])} for item in run.open],
              parallel=run.parallel)
    with stops_recorded(run):
        run.close()
    return run.finish()


def typeset_only(instance, out, tex=None, choice=None, parallel=PARALLEL, title_page=None, gate=None):
    """Typeset the manuscript a previous run left in `out`, with the same checks and repairs.

    The writing run must have ended without leaving machine checks or typesetting open.
    This pass keeps open comparison findings and does not repeat the readings or comparisons.
    If a repair changes any part, `finish` reports the missing comparisons for all numbered statements.
    When a repair has changed a part, the elements without a number are looked for in the manuscript
    as it then stands (Paper.place). `title_page` is a file that names the authors; the manuscript is
    then typeset with that author line, and without it with the one the folder already holds. `gate`
    is a semaphore that bounds the sessions of this pass together with the sessions of whoever shares
    it, as for `produce`."""
    out = Path(out)
    needed = [out / 'materials.json', out / 'plan.json', out / 'parts' / 'abstract.tex']
    if not all(path.is_file() for path in needed):
        raise Stop(f'{out} does not hold a manuscript of this command (materials.json, plan.json, parts/)')
    authors = read_title_page(title_page) if title_page else None
    codes = read_classification(title_page) if title_page else []
    run = Paper(instance, out, tex, choice or {}, parallel, gate=gate)
    if run.recipe is None:
        raise Stop('no TeX command is available: none of ' + ', '.join(ENGINES) + ' is on PATH, and --tex was not given')
    # A resumed writing run can have more than one end before the first follow-up pass.
    produced = written_end(run.log) or {}
    if produced.get('status') not in ('complete', 'no_tex', 'open_findings') or left_failing(produced):
        raise Stop(f'--typeset-only requires the writing run in {out} to end without leaving machine checks '
                   'or typesetting open.')
    # What is open now is what the last end that is not a failure lists: --open-findings may have acted on what the
    # run left. The machine checks and the typesetting are made again here, so what they left before is not kept.
    last = max(number for number, event in enumerate(run.log) if event['event'] == 'end' and event.get('status') != 'failed')
    latest = run.log[last]
    # A pass over what the run left open begins with an `open findings` or a `closing` event. Where one follows
    # that end, the pass was stopped: the parts and state.json are as the pass left them, while that end lists
    # what was open before it. Only --resume brings the pass to its end.
    if any(event['event'] in ('open findings', 'closing') for event in run.log[last + 1:]):
        raise Stop(f'A pass on open findings in {out} was interrupted. Use --resume to finish that pass '
                   'before running --typeset-only.')
    run.open = [item for item in latest.get('open', []) if item['check'] not in (MACHINE, TYPESETTING)]
    run.kept = list(latest['kept'])
    run.closed = list(latest.get('closed', []))
    run.materials = read_json(out / 'materials.json')
    run.take_plan(read_json(out / 'plan.json'), None)  # no session of this pass receives the account of the papers
    run.sketched = run.recorded_draft()  # the briefs of a repair carry the drafted statements, as before
    if authors is not None:
        run.authors, run.codes = authors, codes
        write_json(out / 'title-page.json', {'authors': authors, **({'msc2020': codes} if codes else {})})
    run.parts = {name: read_file(out / 'parts' / (name + '.tex')) for name in ['abstract'] + [s['id'] for s in run.plan['sections']]}
    state = read_json(out / 'state.json')
    run.done, run.readings, run.rewritten = state['done'], state['readings'], state['rewritten']
    run.compared, run.placed = state['compared'], state['placed']
    run.event('typeset only', tex=run.recipe[0])
    with stops_recorded(run):
        if run.settle():
            run.place()  # where the elements without a number stand, when a repair has changed a part since the last check
    return run.finish(recheck=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('instance', type=Path, help='folder of the formally settled research instance')
    parser.add_argument('--out', type=Path, required=True,
                        help='new or empty folder for production, existing run folder for follow-up')
    parser.add_argument('--resume', action='store_true', help='continue an interrupted run from --out. Repeat any '
                        'model, effort, parallelism and TeX options you want to keep')
    parser.add_argument('--parallel', type=int, default=PARALLEL, metavar='N',
                        help=f'allow up to N concurrent sessions (default {PARALLEL})')
    parser.add_argument('--dry-run', action='store_true',
                        help='preview the next step or list open findings without launching sessions or writing files')
    parser.add_argument('--model', help='use PROVIDER/MODEL for every session. By default the first configured '
                                        'model writes and the first review model checks')
    parser.add_argument('--effort', help='set model reasoning effort for writing, planning and repair. With --model '
                                         'this also sets the effort for checks')
    parser.add_argument('--typeset-only', action='store_true', help='repeat machine checks and typesetting on a '
                        'finished manuscript. Repairs can change text without a new reading or mathematical comparison')
    parser.add_argument('--open-findings', nargs='?', const='all', metavar='NUMBERS',
                        help='act on all open findings of a finished paper or select numbers such as 2,5-7. '
                             'Use with --dry-run to list them first')
    parser.add_argument('--draft', action='store_true',
                        help='produce plan.json, study.md and draft.json with proposed statements, formulas and gaps. '
                             'Stop before writing the article')
    parser.add_argument('--from-draft', type=Path, metavar='FOLDER',
                        help='use plan.json, study.md and draft.json. Before running, the operator checks each '
                             'statement and formula in draft.json against its current declaration, excluding '
                             'entries marked "cut": true. A draft gap can name a declaration in closed_by. To add '
                             'a theorem this way, the command applies the same proof check as for --main. '
                             'The command adapts the plan and can repair its structure')
    parser.add_argument('--title-page', type=Path, metavar='FILE',
                        help='JSON with an authors array and optional msc2020 codes. Each author needs a name '
                             'and can include address and email. Replaces both authors and classification. '
                             'Omit the option to retain existing details or start without authors')
    parser.add_argument('--main', metavar='DECLARATION',
                        help='choose another theorem whose own proof is marked settled and formal. The command '
                             'accepts that choice even if opposing proofs prevent the statement from settling '
                             'other statements. Check the same revision with canon_tool.py view INSTANCE DECLARATION '
                             'for the warning "neither side can settle another statement". The paper also numbers '
                             'the result that settles the root in Lean. For a refutation that result is the negation of the root')
    parser.add_argument('--tex', nargs=argparse.REMAINDER, help='put the TeX command last. It consumes all remaining arguments')
    args = parser.parse_args(argv)
    try:
        options = {'--out', '--model', '--effort', '--typeset-only', '--resume', '--parallel', '--dry-run',
                   '--open-findings', '--draft', '--from-draft', '--title-page', '--main'}
        if args.tex is not None and (not args.tex or options & set(args.tex)):
            raise Stop('--tex takes the rest of the command line: name a command after it, and put it last')
        if args.parallel < 1:
            raise Stop('--parallel requires a positive number of concurrent sessions.')
        if args.typeset_only and (args.resume or args.dry_run):
            raise Stop('Use --typeset-only on a finished manuscript without --resume or --dry-run.')
        if args.open_findings is not None and (args.typeset_only or args.resume):
            raise Stop('Use --open-findings without --typeset-only or --resume. '
                       'To continue an interrupted pass on findings, use --resume alone.')
        if (args.draft or args.from_draft or args.main) and (args.typeset_only or args.open_findings is not None):
            raise Stop('Omit --draft, --from-draft and --main with --typeset-only or --open-findings. '
                       'These follow-up commands keep the original choice of main result.')
        if args.title_page and args.open_findings is not None:
            raise Stop('--open-findings keeps the saved title page. Use --title-page during production or '
                       'with --typeset-only.')
        if args.title_page:
            # A title page that the command line names is refused for a character that the script cannot write for
            # TeX, before the run begins (unwritable). A file that cannot be read stops the command here as well.
            strange = unwritable(read_title_page(args.title_page))
            if strange:
                raise Stop(f'Unsupported characters in {args.title_page}: ' + ', '.join(strange) + UNWRITABLE)
        choice = {'model': args.model, 'effort': args.effort}
        # Check before creating the output lock. Typesetting alone uses saved materials and skips replay.
        require_current_instance(args.instance)
        # A dry run writes nothing, so it may be given beside a command that is at work in the folder; no other may.
        with nullcontext() if args.dry_run else alone(args.out):
            if args.open_findings is not None:
                return act_on_open(args.instance, args.out, args.tex, choice, args.parallel, args.open_findings,
                                   args.dry_run)
            if args.typeset_only:
                return typeset_only(args.instance, args.out, args.tex, choice, args.parallel, args.title_page)
            return produce(args.instance, args.out, args.tex, choice, args.parallel, args.resume, args.dry_run,
                           args.draft, args.from_draft, args.title_page, main=args.main)
    except (Stop, OSError, ValueError) as exc:
        # After the reason, what the person does next where the reason alone does not say it (Stop.todo). Such a stop
        # comes from a session, so the folder holds a run, and this command is started again with --resume.
        todo = getattr(exc, 'todo', None)
        print('paper.py: ' + str(exc) + (f'\n{todo} Continue with the same instance and --out and use --resume '
                                         'without --open-findings or --typeset-only.'
                                         if todo else ''), file=sys.stderr)
        return 1


if __name__ == '__main__':
    contain_session_processes()  # whatever a session starts ends with this command
    interrupt_on_termination()  # where the system has no such job, a command that is ended still ends them
    raise SystemExit(main())
