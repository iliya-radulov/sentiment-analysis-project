// The words the model chooses from (HEADLINE_MATCH in the backend). Older analyses hold other numbers.
const WORDS = { 0: 'Matches', 25: 'Loaded words', 50: 'Exaggerated', 75: 'Misleading', 100: 'Contradicted' };

export const spinLabel = (score) => WORDS[score] ?? (score >= 65 ? 'Clickbait' : score >= 35 ? 'Framed' : 'Grounded');
