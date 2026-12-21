from jobtracker.cv import (
    _education_like_template,
    _fill_template_header,
    _append_missing_items,
    _switch_template_items,
    _matching_skill,
    _projects_like_template,
    annotate_skills,
    apply_activity_edit,
    apply_copy_edit,
    apply_education_edit,
    _education_tex,
    _tex_rich,
    pdf_filename,
    pdf_freshness,
    publish_pdf,
    apply_skill_edit,
    catalog,
    experience_entries,
    experience_skills,
    import_experience_activities,
    omit_disabled_activities,
    merge_template_skills,
    omit_disabled_skills,
    view_document,
)


def _document() -> dict:
    return {
        "contractVersion": 1,
        "person": {"given_name": "Ada", "family_name": "Lovelace"},
        "roles": {
            "data_scientist": {"en": {"tagline": "Data Scientist", "headline": "Models"}},
            "python_web_developer": {"en": {"tagline": "Python Web Developer", "headline": "Web"}},
        },
        "jobs": [
            {
                "start_date": "2013-12-01",
                "end_date": "2015-09-01",
                "sort_order": 1,
                "translations": {"en": {"company": "Datahome", "title": "Fullstack developer"}},
                "skills": ["Python", "PostgreSQL"],
                "activities": [
                    {
                        "kind": "heading",
                        "texts": {"python_web_developer": {"en": "Datawork"}},
                    },
                    {"texts": {"python_web_developer": {"en": "Lexical analyzer"}}},
                ],
            },
            {
                "start_date": "2020-01-01",
                "end_date": None,
                "sort_order": 0,
                "translations": {"en": {"company": "Lab", "title": "Scientist"}},
                "skills": ["Python"],
                "activities": [
                    {"texts": {"data_scientist": {"en": "Trained a model"}}},
                ],
            },
        ],
    }


def test_a_pdf_is_current_only_when_it_is_newer_than_the_source():
    assert pdf_freshness(None, 10) == "missing"
    assert pdf_freshness(20, 10) == "current"
    assert pdf_freshness(10, 20) == "stale"


def test_the_pdf_uses_the_position_and_person_in_its_name():
    document = _document()
    assert pdf_filename(document, "en", "python_web_developer") == "cv_python_web_developer_ada_lovelace.pdf"
    document["roles"]["data_scientist"]["en"]["tagline"] = "Data Scientist | Software Dev"
    assert pdf_filename(document, "en", "data_scientist") == "cv_software_dev_ada_lovelace.pdf"


def test_a_compiled_pdf_is_copied_into_the_project_cv_folder(tmp_path):
    source = tmp_path / "build" / "cv_software_dev_ada_lovelace.pdf"
    source.parent.mkdir()
    source.write_bytes(b"%PDF")
    copied = publish_pdf(source, "data_scientist", root=tmp_path)
    assert copied == tmp_path / "documents" / source.name
    assert copied.read_bytes() == b"%PDF"


def test_a_role_keeps_only_its_own_jobs_and_skills():
    document = _document()
    scientist = view_document(document, "data_scientist", "en")
    assert [job["company"] for job in scientist["jobs"]] == ["Lab"]
    assert scientist["skills"] == ["Python"]
    web = view_document(document, "python_web_developer", "en")
    assert [job["company"] for job in web["jobs"]] == ["Datahome"]
    assert [item["body"] for item in web["jobs"][0]["activities"]] == [
        "Datawork",
        "Lexical analyzer",
    ]


def test_catalog_lists_a_format_per_role_and_language():
    listed = catalog(_document())
    labels = [item["label"] for item in listed["formats"]]
    assert "Data Scientist · English" in labels
    assert "Python Web Developer · English" in labels
    assert all(item["lang"] == "en" for item in listed["formats"])


def test_commented_template_lines_are_descriptions_attached_to_a_skill():
    tex = r"""
\begin{experiences}
  \experience
    {Jan 25}{Title}{Co}{Loc}
    {present}{
        \begin{itemize}
            \item Active bullet about Apps Script.
            %\item Commented Gmail report.
        \end{itemize}
    }
\end{experiences}
"""
    document = _document()
    document["jobs"][1]["start_date"] = "2025-01-01"
    document["jobs"][1]["skills"] = ["Python", "Apps Script"]
    added = import_experience_activities(document, tex)
    assert added == 2
    created = document["jobs"][1]["activities"][-2:]
    assert created[0]["skills"] == ["Apps Script"]
    assert created[0]["enabled"] is True
    assert created[1]["enabled"] is False
    assert created[1]["texts"]["data_scientist"]["en"] == "Commented Gmail report."
    omit_disabled_activities(document)
    assert all(item.get("enabled", True) for item in document["jobs"][1]["activities"])
    view = apply_activity_edit(
        document,
        "data_scientist",
        "en",
        sort_order=0,
        op="add",
        body="A new pipeline note.",
        skill="Python",
    )
    assert view["jobs"][0]["activities"][-1]["body"] == "A new pipeline note."
    assert view["jobs"][0]["activities"][-1]["skills"] == ["Python"]
    document["jobs"][1]["skills"] = ["Python", "PostgreSQL"]
    again = apply_activity_edit(
        document,
        "data_scientist",
        "en",
        sort_order=0,
        op="attach",
        index=view["jobs"][0]["activities"][-1]["index"],
        skills=["Python", "PostgreSQL"],
    )
    assert again["jobs"][0]["activities"][-1]["skills"] == ["Python", "PostgreSQL"]
    bare = apply_activity_edit(
        document,
        "data_scientist",
        "en",
        sort_order=0,
        op="add",
        body="A line with no skill yet.",
    )
    assert bare["jobs"][0]["activities"][-1]["body"] == "A line with no skill yet."
    assert bare["jobs"][0]["activities"][-1]["skills"] == []
    assert document["jobs"][1]["skills"] == ["Python", "PostgreSQL"]


def test_a_switched_off_description_is_commented_for_the_pdf():
    tex = "\n".join(
        [
            r"\begin{itemize}",
            r"            \item Translated .NET modules from an existing library to Python",
            r"            \item Visualized specific metrics of the system using PowerBI/DAX",
            r"    %\item Commented Gmail report.",
            r"\end{itemize}",
            "",
        ]
    )
    document = _document()
    document["jobs"][0]["activities"].extend(
        [
            {
                "texts": {
                    "python_web_developer": {
                        "en": "Translated .NET modules from an existing library to Python"
                    }
                },
                "enabled": False,
            },
            {
                "texts": {"python_web_developer": {"en": "Commented Gmail report."}},
                "enabled": True,
            },
        ]
    )
    switched = _switch_template_items(tex, document)
    assert r"%\item Translated .NET modules" in switched
    assert r"\item Visualized specific metrics" in switched
    assert r"%\item Visualized" not in switched
    assert r"\item Commented Gmail report." in switched
    assert r"%\item Commented Gmail report." not in switched


def test_a_checked_description_after_a_comment_is_written_into_the_job():
    tex = "\n".join(
        [
            r"\begin{experiences}",
            r"  \experience",
            r"    {Jan 24}{Python Data Developer}{ESP}{Mex}",
            r"    {Apr 24}{",
            r"        \begin{itemize}",
            r"            \item Developed a RAG pipeline to process thousands of PDF documents from multiple oil companies.",
            r"            %\item Translated .NET modules from an existing library to Python",
            r"        \end{itemize}",
            r"        }",
            r"        {Python}",
            r"\end{experiences}",
            "",
        ]
    )
    document = _document()
    document["jobs"][0]["start_date"] = "2024-01-01"
    document["jobs"][0]["activities"] = [
        {
            "texts": {
                "python_web_developer": {
                    "en": "Developed a RAG pipeline to process thousands of PDF documents from multiple oil companies."
                }
            },
            "enabled": True,
        },
        {
            "texts": {
                "python_web_developer": {
                    "en": "Translated .NET modules from an existing library to Python"
                }
            },
            "enabled": False,
        },
        {
            "texts": {
                "python_web_developer": {
                    "en": "Implemented Redis for caching and WebSockets."
                }
            },
            "skills": ["Redis", "Route 53"],
            "enabled": True,
        },
    ]
    result = _append_missing_items(tex, document, "python_web_developer", "en")
    assert result.index("RAG pipeline") < result.index("%\\item Translated .NET")
    assert result.index("%\\item Translated .NET") < result.index(r"\item Implemented Redis")
    assert result.index(r"\item Implemented Redis") < result.index(r"\end{itemize}")
    assert "{Python, Redis, Route 53}" in result


def test_skills_stay_on_the_skill_line_when_a_commented_header_is_above_the_job():
    tex = "\n".join(
        [
            r"\experience",
            "\t%{Jan 25}{Data Scientist and Apps Script Developer}{TCS (Google Workspace)}{Mex (Gdl)}",
            "\t{Jan 25}{Apps Script Developer}{TCS (Google Workspace)}{Mex (Gdl)}",
            r"    {present}{",
            r"        \begin{itemize}",
            r"            \item Designed and implemented scripts using Python and Google Apps Script.",
            r"        \end{itemize}",
            r"        }",
            r"        {Python, Apps Script}",
            "",
        ]
    )
    document = _document()
    document["jobs"][0]["start_date"] = "2025-01-01"
    document["jobs"][0]["activities"] = [
        {
            "texts": {
                "python_web_developer": {
                    "en": "A new checked line about Redis caching for Workspace."
                }
            },
            "skills": ["Redis"],
            "enabled": True,
        }
    ]
    result = _append_missing_items(tex, document, "python_web_developer", "en")
    assert "{TCS (Google Workspace)}{Mex (Gdl)}" in result
    assert "Google Workspace)," not in result
    assert "{Python, Apps Script, Redis}" in result


def test_a_new_description_can_introduce_a_skill():
    document = _document()
    view = apply_activity_edit(
        document,
        "data_scientist",
        "en",
        sort_order=0,
        op="add",
        body="Kept a ledger in Zig.",
        skills=["Python", "Zig"],
    )
    assert document["jobs"][1]["skills"] == ["Python", "Zig"]
    last = view["jobs"][0]["activities"][-1]
    assert last["body"] == "Kept a ledger in Zig."
    assert last["skills"] == ["Python", "Zig"]


def test_experience_file_keeps_skill_names_beside_commented_bullets():
    tex = r"""
\begin{experiences}
  \experience
    {Jan 25}{Apps Script Developer}{TCS}{Mex}
    {present}{
        \begin{itemize}
            \item Active bullet.
            %\item Commented bullet that still belongs to this job.
        \end{itemize}
        }
        {Python, Apps Script, GCP, Vertex}
\end{experiences}
"""
    assert experience_skills(tex) == [("2025-01", ["Python", "Apps Script", "GCP", "Vertex"])]


def test_a_skill_missing_from_the_template_stays_and_can_be_switched_off():
    merged, disabled = merge_template_skills(
        ["Python", "React.js"],
        ["Python", "Apps Script", "Vertex"],
    )
    assert merged == ["Python", "Apps Script", "Vertex", "React.js"]
    assert disabled == ["React.js"]
    document = _document()
    document["jobs"][0]["skills"] = merged
    omit_disabled_skills(document, {"1": ["React.js"]})
    assert document["jobs"][0]["skills"] == ["Python", "Apps Script", "Vertex"]
    view = annotate_skills(view_document(document, "python_web_developer", "en"), {"1": ["React.js"]})
    listed = {skill["name"]: skill["enabled"] for skill in view["jobs"][0]["skills"]}
    assert listed["Vertex"] is True
    assert "React.js" not in listed


def test_adding_a_skill_to_a_role_stays_on_that_roles_jobs():
    document = _document()
    view = apply_skill_edit(document, "python_web_developer", "en", scope="role", op="add", name="Rust")
    assert "Rust" in view["skills"]
    assert document["jobs"][0]["skills"] == ["Python", "PostgreSQL", "Rust"]
    assert document["jobs"][1]["skills"] == ["Python"]


def test_the_view_includes_the_pickup_paragraph_and_education_for_the_language():
    document = _document()
    document["education"] = [
        {
            "period": "2015-2018",
            "translations": {
                "en": {"title": "Master in Computer Science", "detail": "University of Bonn, Germany"},
                "de": {"title": "Master in Informatik", "detail": "Universität Bonn"},
            },
        }
    ]
    view = view_document(document, "python_web_developer", "en")
    assert view["headline"] == "Web"
    assert view["education"] == [
        {
            "index": 0,
            "period": "2015-2018",
            "title": "Master in Computer Science",
            "detail": "University of Bonn, Germany",
        }
    ]
    apply_copy_edit(
        document,
        "python_web_developer",
        "en",
        tagline="Python Web Developer",
        headline="Builds web services.",
    )
    apply_education_edit(
        document,
        "en",
        op="update",
        index=0,
        period="2015-2018",
        title="Master in Computer Science",
        detail="University of Bonn",
    )
    updated = view_document(document, "python_web_developer", "en")
    assert updated["headline"] == "Builds web services."
    assert updated["education"][0]["detail"] == "University of Bonn"
    assert document["roles"]["data_scientist"]["en"]["headline"] == "Models"
    tex = _education_tex(document, "en")
    assert "\\educationentry" in tex
    assert "{2015--2018}" in tex
    assert "{Master in Computer Science}" in tex


def test_education_and_projects_follow_the_template_commands():
    education = _education_like_template(
        "\\sectionTitle{Education}{\\faMortarBoard}\n"
        "\\begin{scholarship}\n"
        "    \\scholarshipentry{2022-2028}\n"
        "\t{\\textbf{Bachelor in Mathematics}, Universidad Abierta y a Distancia de México, Mexico}\n"
        "\\end{scholarship}\n"
    )
    assert "\\begin{education}" in education
    assert "\\educationentry" in education
    assert "{2022--2028}" in education
    assert "{Bachelor in Mathematics}" in education
    assert "Universidad Abierta y a Distancia de México · Mexico" in education

    projects = _projects_like_template(
        "\\sectionTitle{Personal projects}{\\faLaptop}\n"
        "\\begin{projects}\n"
        "\t\\project\n"
        "\t{Tree Trie}{2020}\n"
        "\t{\\github{example/trie}}\n"
        "\t{A trie.}\n"
        "\t{c++, python}\n"
        "\\end{projects}\n"
    )
    assert projects.index("{Tree Trie}") < projects.index("{\\github{example/trie}}")
    assert projects.index("{\\github{example/trie}}") < projects.index("{2020}")


def test_pickup_markup_becomes_bold_and_cursive_in_latex():
    assert _tex_rich("A **bold** and *cursive* line.") == r"A \textbf{bold} and \textit{cursive} line."
    assert _tex_rich("***both***") == r"\textbf{\textit{both}}"


def test_compile_header_uses_the_hand_template():
    filled = _fill_template_header(
        "\\documentclass[firaSans,alternative]{documentcv}\n"
        "\\hypersetup{pdftitle={Ada Lovelace - CV - Data Scientist}}\n"
        "\\tagline{Data Scientist}\n"
        "%\\tagline{Python Software Developer}\n"
        "\\headline{\nData scientist.\n}\n"
        "\\makecvheader[harvard]\n",
        tagline="Python Web Developer",
        headline="Software engineer | Python web development.",
        person="Ada Lovelace",
    )
    assert "\\documentclass[firaSans,alternative]{documentcv}" in filled
    assert "\\makecvheader[harvard]" in filled
    assert "\\tagline{Python Web Developer}" in filled
    assert "%\\tagline{Python Software Developer}" in filled
    assert "\\headline{Software engineer | Python web development.}" in filled
    assert "pdftitle={Ada Lovelace - CV - Python Web Developer}" in filled


def test_a_skill_matches_a_word_not_a_join_across_words():
    skills = ["Python", ".NET", "RAG", "Spark", "PowerBI"]
    assert _matching_skill("Developed a RAG pipeline to process documents.", skills) == "RAG"
    assert _matching_skill("Translated .NET modules from an existing library to Python", skills) == "Python"
    assert _matching_skill("Analyzed production data using PySpark.", skills) == "Spark"
    assert _matching_skill("Visualized metrics using PowerBI/DAX", skills) == "PowerBI"


def test_template_entries_keep_commented_descriptions():
    entries = experience_entries(
        r"""
\begin{experiences}
  \experience
    {Jan 25}{Apps Script Developer}{TCS (Google Workspace)}{Mex (Gdl)}
    {present}{
        \begin{itemize}
            \item Active bullet about Apps Script.
            %\item Commented Gmail report.
        \end{itemize}
        }
        {Python, Apps Script, Vertex}
\end{experiences}
"""
    )
    assert entries[0]["company"] == "TCS (Google Workspace)"
    assert entries[0]["end_date"] is None
    assert entries[0]["skills"] == ["Python", "Apps Script", "Vertex"]
    assert entries[0]["activities"][1]["body"] == "Commented Gmail report."
    assert entries[0]["activities"][1]["enabled"] is False


def test_a_job_skill_can_be_replaced_on_its_own():
    document = _document()
    view = apply_skill_edit(
        document,
        "python_web_developer",
        "en",
        scope="job",
        sort_order=1,
        skills=["Python", "Django"],
    )
    assert view["jobs"][0]["skills"] == ["Python", "Django"]
    assert document["jobs"][1]["skills"] == ["Python"]
