import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { FlashcardsTab } from './FlashcardsTab';
import { SAMPLE_CHAPTERS, SAMPLE_SETTINGS } from '../test/fixtures';

const baseProps = {
  settings: SAMPLE_SETTINGS,
  onSeek: vi.fn(),
  onRegenerate: vi.fn(),
  regenerating: false,
  regenerateError: null,
};

describe('FlashcardsTab', () => {
  it('renders backend cards, flips answers, shows source context, and filters by chapter', async () => {
    const user = userEvent.setup();
    render(<FlashcardsTab {...baseProps} chapters={SAMPLE_CHAPTERS} />);

    expect(screen.getByText('What is linear independence?')).toBeInTheDocument();
    expect(screen.getByText('How is a basis defined?')).toBeInTheDocument();
    expect(screen.getByText('What does the rank of a matrix measure?')).toBeInTheDocument();
    expect(screen.getAllByText('Relaxed filter')).toHaveLength(1);
    expect(screen.getAllByText('Support 0.91')).toHaveLength(1);

    const firstCard = screen.getByText('What is linear independence?').closest('section')!;
    expect(
      within(firstCard).queryByText(/No vector in the set can be written/),
    ).not.toBeInTheDocument();
    await user.click(within(firstCard).getByRole('button', { name: /reveal answer/i }));
    expect(
      within(firstCard).getByText('No vector in the set can be written as a combination of the others.'),
    ).toBeInTheDocument();

    await user.click(within(firstCard).getByRole('button', { name: /source context/i }));
    expect(
      within(firstCard).getByText(
        'A set of vectors is linearly independent when none is a linear combination of the rest.',
      ),
    ).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText('Filter by chapter'), '2');
    expect(screen.getByText('What does the rank of a matrix measure?')).toBeInTheDocument();
    expect(screen.queryByText('What is linear independence?')).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText('Filter by chapter'), 'all');
    await user.click(screen.getByRole('button', { name: /reveal all answers/i }));
    expect(
      screen.getByText('A linearly independent spanning set for the vector space.'),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /hide answers/i }));
    expect(
      screen.queryByText('A linearly independent spanning set for the vector space.'),
    ).not.toBeInTheDocument();
  });

  it('shows aggregate diagnostics and a relaxed regeneration panel when there are zero cards', async () => {
    const user = userEvent.setup();
    const onRegenerate = vi.fn();
    const chapters = SAMPLE_CHAPTERS.map((chapter) => ({
      ...chapter,
      cards: [],
      card_diagnostics: {
        candidates: 10,
        kept: 0,
        rejected: { low_support: 6, duplicate: 4 },
        filter_profile: 'standard' as const,
        attempts: 2,
      },
    }));

    render(<FlashcardsTab {...baseProps} chapters={chapters} onRegenerate={onRegenerate} />);

    expect(screen.getByText(/No flashcards passed the quality filters/i)).toBeInTheDocument();
    expect(screen.getByText('Filtering diagnostics')).toBeInTheDocument();
    expect(screen.getByText('Candidates')).toBeInTheDocument();
    expect(screen.getByText(/Low support/i)).toBeInTheDocument();
    expect(screen.getByText(/Duplicate/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /regenerate with relaxed filters/i }));
    const panel = screen.getByRole('region', { name: 'Regenerate flashcards' });
    expect(within(panel).getByLabelText('Filter profile')).toHaveValue('relaxed');
    expect(within(panel).getByLabelText('Cards per chapter')).toHaveValue('4');

    await user.click(within(panel).getByRole('button', { name: /regenerate cards/i }));
    expect(onRegenerate).toHaveBeenCalledWith({
      cards_per_chapter: 4,
      filter_profile: 'relaxed',
    });
  });

  it('closes the regenerate panel with Escape and posts requested settings', async () => {
    const user = userEvent.setup();
    const onRegenerate = vi.fn();
    render(<FlashcardsTab {...baseProps} chapters={SAMPLE_CHAPTERS} onRegenerate={onRegenerate} />);

    await user.click(screen.getByRole('button', { name: /^regenerate$/i }));
    expect(screen.getByRole('region', { name: 'Regenerate flashcards' })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Filter profile'), 'relaxed');
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('region', { name: 'Regenerate flashcards' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^regenerate$/i }));
    const panel = screen.getByRole('region', { name: 'Regenerate flashcards' });
    await user.selectOptions(within(panel).getByLabelText('Filter profile'), 'relaxed');
    await user.click(within(panel).getByRole('button', { name: /regenerate cards/i }));
    expect(onRegenerate).toHaveBeenCalledWith({
      cards_per_chapter: 3,
      filter_profile: 'relaxed',
    });
  });
});
