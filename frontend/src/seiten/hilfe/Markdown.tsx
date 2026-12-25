// [Z-03] Markdown sicher darstellen: react-markdown baut React-Elemente, rohes HTML in der Datei wird nicht ausgeführt.
import { Anchor, Code, Table } from '@mantine/core';
import ReactMarkdown, { type Components } from 'react-markdown';
import { Link } from 'react-router';
import remarkGfm from 'remark-gfm';

const TEILE: Components = {
  a: ({ href, children }) =>
    href?.startsWith('#') ? (
      <Anchor component={Link} to={{ hash: href }}>
        {children}
      </Anchor>
    ) : (
      <Anchor href={href} target="_blank" rel="noreferrer">
        {children}
      </Anchor>
    ),
  // [T-01] Breite Tabellen am Handy seitlich schieben, nicht die ganze Seite
  table: ({ children }) => (
    <Table.ScrollContainer minWidth={480} my="sm">
      <Table striped withTableBorder fz="sm" verticalSpacing={6}>
        {children}
      </Table>
    </Table.ScrollContainer>
  ),
  thead: ({ children }) => <Table.Thead>{children}</Table.Thead>,
  tbody: ({ children }) => <Table.Tbody>{children}</Table.Tbody>,
  tr: ({ children }) => <Table.Tr>{children}</Table.Tr>,
  th: ({ children }) => <Table.Th>{children}</Table.Th>,
  td: ({ children }) => <Table.Td>{children}</Table.Td>,
  pre: ({ children }) => <pre style={{ overflowX: 'auto', padding: 12, borderRadius: 8, background: 'var(--mantine-color-default-hover)' }}>{children}</pre>,
  code: ({ children }) => <Code style={{ overflowWrap: 'anywhere' }}>{children}</Code>,
};

export function Markdown({ text }: { text: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={TEILE}>
      {text}
    </ReactMarkdown>
  );
}
