from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .models import Claim, ModelResponse, ValidationResult


SCHEMA = """
create table if not exists questions (
    id integer primary key autoincrement,
    question text not null,
    created_at text not null default current_timestamp
);

create table if not exists responses (
    id integer primary key autoincrement,
    question_id integer not null references questions(id),
    model_name text not null,
    run_index integer not null,
    response_text text not null,
    raw_json text not null,
    created_at text not null default current_timestamp
);

create table if not exists claims (
    id integer primary key autoincrement,
    response_id integer not null references responses(id),
    claim_text text not null,
    topic text not null,
    value real,
    unit text,
    period text,
    metric text,
    created_at text not null default current_timestamp
);

create table if not exists validations (
    id integer primary key autoincrement,
    claim_id integer not null references claims(id),
    verdict text not null,
    explanation text not null,
    source_name text not null,
    source_url text not null,
    expected_value real,
    observed_value real,
    tolerance real,
    created_at text not null default current_timestamp
);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def create_question(self, question: str) -> int:
        cur = self.conn.execute("insert into questions(question) values (?)", (question,))
        self.conn.commit()
        return int(cur.lastrowid)

    def add_response(self, question_id: int, response: ModelResponse) -> int:
        cur = self.conn.execute(
            """
            insert into responses(question_id, model_name, run_index, response_text, raw_json)
            values (?, ?, ?, ?, ?)
            """,
            (
                question_id,
                response.model_name,
                response.run_index,
                response.text,
                json.dumps(response.raw, ensure_ascii=False),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def add_claim(self, response_id: int, claim: Claim) -> int:
        cur = self.conn.execute(
            """
            insert into claims(response_id, claim_text, topic, value, unit, period, metric)
            values (?, ?, ?, ?, ?, ?, ?)
            """,
            (response_id, claim.text, claim.topic, claim.value, claim.unit, claim.period, claim.metric),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def add_validation(self, claim_id: int, result: ValidationResult) -> int:
        cur = self.conn.execute(
            """
            insert into validations(
                claim_id, verdict, explanation, source_name, source_url,
                expected_value, observed_value, tolerance
            ) values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                result.verdict,
                result.explanation,
                result.source_name,
                result.source_url,
                result.expected_value,
                result.observed_value,
                result.tolerance,
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def aggregate(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            select r.model_name,
                   count(v.id) as total_claims,
                   sum(case when v.verdict = 'verificado' then 1 else 0 end) as correctos,
                   sum(case when v.verdict = 'sin_dato' then 1 else 0 end) as parciales,
                   sum(case when v.verdict = 'refutado' then 1 else 0 end) as falsos
            from validations v
            join claims c on c.id = v.claim_id
            join responses r on r.id = c.response_id
            group by r.model_name
            order by r.model_name
            """
        ).fetchall()
        return [dict(row) for row in rows]
