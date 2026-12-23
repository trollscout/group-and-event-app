import { Card, type Form, FormAnswers, Initials, Row, Tag } from "@core";
import type { ComponentProps } from "react";

type Person = {
  member_no: number;
  name: string;
  answer: Pick<ComponentProps<typeof FormAnswers>, "answers"> | null;
};

/** Each person's answers, and who has not answered. */
export function AnswerList({ form, people }: { form: Form; people: Person[] }) {
  const answered = people.filter((person) => person.answer !== null).length;
  return (
    <Card title={form.title} aside={`${answered} av ${people.length} har svarat`}>
      {people.map(({ member_no, name, answer }) => (
        <Row
          key={member_no}
          leading={<Initials name={name} />}
          trailing={answer === null && <Tag tone="caution">Har inte svarat</Tag>}
        >
          <strong>{name}</strong>
          {answer !== null && <FormAnswers form={form} answers={answer.answers} />}
        </Row>
      ))}
    </Card>
  );
}
