__Note: NEVER READ API-KEY.JSON. It contains the API key for Claude. For reading from the program itself, the organization of the file is `{"claude-key": "key"}`__

## Overview - Project NegotiAItor
We want to build a tool that will help me prepare for negotiations. In the negotiation context, we are constantly looking for ways to refine our arguments, especially searching for hole or situations that we have not thought about. As a way to help us prep, we want to simulate a negotiation between two AI agents, with a third acting as an observer analyzing the decisions that are being made by each and drawing conclusions about what would be good for the real negotiation.  

## Frontend
The frontend for this project should have a UI where the user is able to:

1) The user should define the roles who are negotiating. For example, if it is in the labor context, it can be the boss and the union. __The user should also give the role they would be acting as in a real negotiation so that the AI observer can know what to base the feedback on (this can be something like starring the role of interest)__.

2) Upload documents that give the context of the negotiation or, alternatively, a textbox where the user can direclty enter this information.

3) For the simulated negotiation, it should be turn-based: one AI agents says something and then the other responds to it. The user should be able to see the back and forth between the AI agents as messages (like text messaging). _Note: the user should be able to specifiy the maximum number of turn there can be at the start in the case that the negotiation is not resolved._

4) Once the simulated negotiation is finished, the observer should give it's analysis. This should include:
    - General thoughts on how the negotiation went.
    - Opportunities the observer thinks were missed by the role of interest the user indicated.
    - The gaps/holes in the argument that the role of interest had. 
    - Information that the observer thinks would be necessary to obtain before the negotiation (if possible).

## Logistical
The AI agents who are negotiating should be low-cost Haiku models. The observer should be Sonnet. 

## Technical
- As mentioned in the note at the top of the file, our Claude API key is in `api-key.json`. __Claude itself should never read this file__. 

- We should use NPM + TypeScript + React for the frontend. Instead of TailwindCSS, use SASS and the `BEM (Block, Element, Modifier)` guide for semantic class names. Lean into the principle of locality with CSS modules.

- For the backend, use Python with FastAPI.

- Also, use the `cs2822r` Conda environment (if available on the machine).

- Lean towards asking questions!