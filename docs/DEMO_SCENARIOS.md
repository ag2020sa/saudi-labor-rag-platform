# Demo Scenarios

This project includes four browser-validated product scenarios that show the RAG boundary clearly.

## 1. Greeting

The system answers greetings briefly and does not run retrieval.

Demo URL:

`http://localhost:3000/?autoAsk=1&q=%D9%83%D9%8A%D9%81%20%D8%A7%D9%84%D8%AD%D8%A7%D9%84`

![Greeting guidance](screenshots/01-greeting.png)

## 2. Out Of Scope

The system redirects weather/general questions instead of forcing unrelated labor-law citations.

Demo URL:

`http://localhost:3000/?autoAsk=1&q=%D9%83%D9%8A%D9%81%20%D8%A7%D9%84%D8%B7%D9%82%D8%B3%20%D8%A7%D9%84%D9%8A%D9%88%D9%85`

![Out of scope guidance](screenshots/02-weather-out-of-scope.png)

## 3. Ambiguous Labor Question

The system asks for clarification before retrieval when the user intent is too vague.

Demo URL:

`http://localhost:3000/?autoAsk=1&q=%D9%88%D8%B4%20%D9%88%D8%B6%D8%B9%D9%8A%D8%9F`

![Ambiguous question guidance](screenshots/03-ambiguous.png)

## 4. Grounded Labor-Law Answer

The system enters RAG only when the question is inside the Saudi labor-law domain.

Demo URL:

`http://localhost:3000/?autoAsk=1&q=%D9%85%D8%B3%D8%A7%D8%A1%20%D8%A7%D9%84%D8%AE%D9%8A%D8%B1%D8%8C%20%D9%83%D9%85%20%D8%B9%D8%AF%D8%AF%20%D8%A3%D9%8A%D8%A7%D9%85%20%D8%A7%D9%84%D8%A5%D8%AC%D8%A7%D8%B2%D8%A9%20%D8%A7%D9%84%D8%B3%D9%86%D9%88%D9%8A%D8%A9%D8%9F`

![Grounded labor-law answer](screenshots/04-labor-answer.png)

## What This Demonstrates

- Query admission happens before retrieval.
- Greetings and general questions do not waste RAG calls.
- Ambiguous workplace questions are clarified instead of hallucinated.
- Domain questions receive cited, source-grounded answers.
