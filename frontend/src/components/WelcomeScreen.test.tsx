import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { WelcomeScreen } from './WelcomeScreen'

describe('WelcomeScreen', () => {
  it('creates a participant from the selected display name', async () => {
    const onCreateIdentity = vi.fn().mockResolvedValue(undefined)
    render(
      <WelcomeScreen
        error={null}
        loading={false}
        onCreateIdentity={onCreateIdentity}
      />,
    )

    fireEvent.change(screen.getByLabelText('Your display name'), {
      target: { value: '  Alice  ' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    await waitFor(() => {
      expect(onCreateIdentity).toHaveBeenCalledWith('Alice')
    })
  })

  it('shows server errors and does not submit a blank identity', () => {
    const onCreateIdentity = vi.fn()
    render(
      <WelcomeScreen
        error="Could not create participant."
        loading={false}
        onCreateIdentity={onCreateIdentity}
      />,
    )

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Could not create participant.',
    )
    expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled()
    expect(onCreateIdentity).not.toHaveBeenCalled()
  })
})
