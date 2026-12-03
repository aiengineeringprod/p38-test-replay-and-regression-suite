import { describe, expect, test } from "vitest";
import { allAnswered, scoreQuiz } from "./logic";
import { quizzes } from "./knowledge-data";

const firstTrack = Object.values(quizzes)[0];

describe("learning tracks", () => {
  test("every track has seven well-formed questions and at least four tracks", () => {
    const tracks = Object.keys(quizzes);
    expect(tracks.length).toBeGreaterThanOrEqual(4);
    for (const track of tracks) {
      expect(quizzes[track]).toHaveLength(7);
      for (const question of quizzes[track]) {
        expect(question.options).toHaveLength(3);
        expect([0, 1, 2]).toContain(question.correct);
        expect(question.explanation.length).toBeGreaterThan(20);
      }
    }
  });

  test("correct answers are spread over all three positions", () => {
    const positions = new Set(Object.values(quizzes).flat().map((question) => question.correct));
    expect(positions.size).toBe(3);
  });
});

describe("quiz state", () => {
  test("grading needs an answer for every question", () => {
    expect(allAnswered(7, { 0: 1 })).toBe(false);
    expect(allAnswered(7, Object.fromEntries(firstTrack.map((_, i) => [i, 0])))).toBe(true);
  });

  test("a full set of correct answers scores all seven", () => {
    const answers = Object.fromEntries(firstTrack.map((question, i) => [i, question.correct]));
    expect(scoreQuiz(firstTrack, answers)).toBe(7);
  });

  test("an incorrect answer earns no credit", () => {
    const answers = Object.fromEntries(firstTrack.map((question, i) => [i, (question.correct + 1) % 3]));
    expect(scoreQuiz(firstTrack, answers)).toBe(0);
  });

  test("unanswered questions score zero", () => {
    expect(scoreQuiz(firstTrack, {})).toBe(0);
  });
});
