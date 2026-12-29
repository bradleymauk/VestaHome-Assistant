"""Read/send/readback ownership with synthetic operations and event-gated waits."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus, ReadbackStatus
from custom_components.vestahome.errors import (
    CannotConnect,
    DeliveryUncertain,
    InvalidAuth,
    InvalidPublishMessage,
    OperationBusy,
)

VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"
SEND = "custom_components.vestahome.coordinator.async_publish_message"
BLANK = LogicalMessage.blank()
TARGET = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
OTHER = LogicalMessage(tuple(("B",) * 22 for _ in range(6)))


@pytest.fixture
async def loaded(hass):
    entry = MockConfigEntry(
        domain="vestahome",
        data={"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"},
        pref_disable_polling=True,
    )
    entry.add_to_hass(hass)
    with patch(VERIFY, return_value=BLANK):
        assert await hass.config_entries.async_setup(entry.entry_id)
    yield entry.runtime_data, entry
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)


async def reached(event):
    await asyncio.wait_for(event.wait(), 2)


@pytest.mark.parametrize(
    "observed,status", [(TARGET, ReadbackStatus.MATCHED), (OTHER, ReadbackStatus.DIFFERENT)]
)
async def test_ack_is_not_current_state_and_one_readback_works_with_polling_disabled(
    loaded, observed, status
):
    coordinator, _ = loaded
    waiting, release = asyncio.Event(), asyncio.Event()

    async def wait():
        waiting.set()
        await release.wait()

    with (
        patch(SEND) as send,
        patch(VERIFY, return_value=observed) as read,
        patch.object(coordinator, "_wait_for_readback", side_effect=wait),
    ):
        await coordinator.async_publish(TARGET, strategy="row")
        await reached(waiting)
        assert coordinator.publish_status is PublishStatus.ACKNOWLEDGED
        assert coordinator.readback_status is ReadbackStatus.PENDING
        assert coordinator.data == BLANK
        read.assert_not_called()
        task = coordinator._verification_task
        release.set()
        await task
        assert read.await_count == 1
        assert send.await_count == 1
        assert coordinator.data == observed
        assert coordinator.readback_status is status


async def test_readback_failure_retains_last_good_state_without_resending(loaded):
    coordinator, _ = loaded
    with (
        patch(SEND) as send,
        patch(VERIFY, side_effect=CannotConnect()) as read,
        patch.object(coordinator, "_wait_for_readback", new=AsyncMock()),
    ):
        await coordinator.async_publish(TARGET)
        await coordinator._verification_task
        assert coordinator.data == BLANK
        assert coordinator.publish_status is PublishStatus.ACKNOWLEDGED
        assert coordinator.readback_status is ReadbackStatus.FAILED
        assert not coordinator.last_update_success
        assert send.await_count == read.await_count == 1


@pytest.mark.parametrize(
    "failure,status",
    [(DeliveryUncertain(), PublishStatus.UNCERTAIN), (InvalidAuth(), PublishStatus.FAILED)],
)
async def test_failed_send_has_no_readback_or_optimistic_current_update(loaded, failure, status):
    coordinator, _ = loaded
    with patch(SEND, side_effect=failure) as send, patch(VERIFY) as read:
        with pytest.raises(type(failure)):
            await coordinator.async_publish(TARGET)
        assert coordinator.publish_status is status
        assert coordinator.readback_status is ReadbackStatus.IDLE
        assert coordinator.data == BLANK
        assert coordinator._verification_task is None
        assert send.await_count == 1
        read.assert_not_called()


async def test_publish_cancels_late_read_and_waits_for_resource_release(loaded):
    coordinator, _ = loaded
    started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    sent = asyncio.Event()
    active = peak = 0

    async def read(*args, product):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        started.set()
        try:
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
            return OTHER
        finally:
            active -= 1

    async def send(*args, **kwargs):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        sent.set()
        active -= 1

    with patch(VERIFY, side_effect=read), patch(SEND, side_effect=send):
        refresh = asyncio.create_task(coordinator.async_refresh())
        await reached(started)
        publication = asyncio.create_task(coordinator.async_publish(TARGET))
        try:
            await reached(cancelled)
            assert not sent.is_set()
            release.set()
            await refresh
            await publication
            assert peak == 1
            assert coordinator.data == BLANK
        finally:
            release.set()
            await coordinator.async_shutdown()
            await asyncio.gather(refresh, publication, return_exceptions=True)


async def test_second_send_is_rejected_and_manual_read_waits_for_post(loaded):
    coordinator, _ = loaded
    started, release = asyncio.Event(), asyncio.Event()

    async def send(*args, **kwargs):
        started.set()
        await release.wait()

    with patch(SEND, side_effect=send) as post, patch(VERIFY, return_value=TARGET) as read:
        first = asyncio.create_task(coordinator.async_publish(TARGET))
        await reached(started)
        try:
            with pytest.raises(OperationBusy):
                await coordinator.async_publish(OTHER)
            refresh = asyncio.create_task(coordinator.async_refresh())
            await asyncio.sleep(0)
            read.assert_not_called()
            release.set()
            await first
            await refresh
            assert post.await_count == read.await_count == 1
            assert coordinator.data == TARGET
        finally:
            release.set()
            await coordinator.async_shutdown()
            await asyncio.gather(first, return_exceptions=True)


@pytest.mark.parametrize("action", ["manual", "publish", "shutdown"])
async def test_new_foreground_work_supersedes_delayed_readback(loaded, action):
    coordinator, _ = loaded
    waiting = asyncio.Event()

    async def wait():
        waiting.set()
        await asyncio.Event().wait()

    with (
        patch(SEND) as send,
        patch(VERIFY, return_value=OTHER) as read,
        patch.object(coordinator, "_wait_for_readback", side_effect=wait),
    ):
        await coordinator.async_publish(TARGET)
        await reached(waiting)
        previous = coordinator._verification_task
        if action == "manual":
            await coordinator.async_refresh()
            assert coordinator.readback_status is ReadbackStatus.SUPERSEDED
            assert read.await_count == 1
        elif action == "publish":
            await coordinator.async_publish(OTHER)
            assert send.await_count == 2
            read.assert_not_called()
        else:
            await coordinator.async_shutdown()
            assert coordinator.readback_status is ReadbackStatus.SUPERSEDED
            read.assert_not_called()
        await asyncio.gather(previous, return_exceptions=True)
        assert previous.done()
        await coordinator.async_shutdown()


async def test_invalid_replacement_does_not_cancel_pending_verification(loaded):
    coordinator, _ = loaded
    waiting = asyncio.Event()

    async def wait():
        waiting.set()
        await asyncio.Event().wait()

    with patch(SEND) as send, patch.object(coordinator, "_wait_for_readback", side_effect=wait):
        await coordinator.async_publish(TARGET)
        await reached(waiting)
        task = coordinator._verification_task
        unsupported = LogicalMessage(tuple(("Filled",) * 22 for _ in range(6)))
        with pytest.raises(InvalidPublishMessage):
            await coordinator.async_publish(unsupported)
        assert coordinator._verification_task is task
        assert not task.done()
        assert send.await_count == 1
        await coordinator.async_shutdown()


@pytest.mark.parametrize("shutdown", [False, True])
@pytest.mark.parametrize("late_failure", [None, InvalidAuth()])
async def test_cancelled_send_preserves_actual_ack_or_uncertainty_and_drains(
    loaded, shutdown, late_failure
):
    coordinator, _ = loaded
    started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def send(*args, **kwargs):
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            cancelled.set()
            await release.wait()
        if late_failure:
            raise late_failure

    with patch(SEND, side_effect=send) as post, patch(VERIFY) as read:
        publication = asyncio.create_task(coordinator.async_publish(TARGET))
        await reached(started)
        stopping = asyncio.create_task(coordinator.async_shutdown()) if shutdown else None
        if not shutdown:
            publication.cancel()
        try:
            await reached(cancelled)
            if stopping:
                assert not stopping.done()
            release.set()
            if stopping:
                await stopping
            with pytest.raises(asyncio.CancelledError):
                await publication
            assert coordinator.publish_status is (
                PublishStatus.ACKNOWLEDGED if late_failure is None else PublishStatus.UNCERTAIN
            )
            assert coordinator.data == BLANK
            assert coordinator._verification_task is None
            assert post.await_count == 1
            read.assert_not_called()
        finally:
            release.set()
            await coordinator.async_shutdown()
            await asyncio.gather(publication, return_exceptions=True)


async def test_closed_coordinator_cannot_dispatch_or_change_state(loaded):
    coordinator, _ = loaded
    await coordinator.async_shutdown()
    with patch(SEND) as send, patch(VERIFY) as read:
        with pytest.raises(asyncio.CancelledError):
            await coordinator.async_publish(TARGET)
        await coordinator.async_refresh()
        send.assert_not_called()
        read.assert_not_called()
        assert coordinator.data == BLANK


async def test_active_readback_cannot_overwrite_a_new_manual_read(loaded):
    coordinator, _ = loaded
    started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    calls = 0

    async def read(*args, product):
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
            return TARGET
        return OTHER

    with (
        patch(SEND),
        patch(VERIFY, side_effect=read),
        patch.object(coordinator, "_wait_for_readback", new=AsyncMock()),
    ):
        await coordinator.async_publish(TARGET)
        verification = coordinator._verification_task
        await reached(started)
        refresh = asyncio.create_task(coordinator.async_refresh())
        try:
            await reached(cancelled)
            release.set()
            await refresh
            await asyncio.gather(verification, return_exceptions=True)
            assert calls == 2
            assert coordinator.data == OTHER
            assert coordinator.readback_status is ReadbackStatus.SUPERSEDED
        finally:
            release.set()
            await coordinator.async_shutdown()
            await asyncio.gather(refresh, return_exceptions=True)


async def test_cancellation_before_dispatch_does_not_claim_delivery_uncertainty(loaded):
    coordinator, _ = loaded
    started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def read(*args, product):
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            cancelled.set()
            await release.wait()
        return OTHER

    with patch(VERIFY, side_effect=read), patch(SEND) as post:
        refresh = asyncio.create_task(coordinator.async_refresh())
        await reached(started)
        publication = asyncio.create_task(coordinator.async_publish(TARGET))
        try:
            await reached(cancelled)
            publication.cancel()
            with pytest.raises(asyncio.CancelledError):
                await publication
            assert coordinator.publish_status is PublishStatus.CANCELLED
            post.assert_not_called()
            release.set()
            await refresh
            assert coordinator.data == BLANK
        finally:
            release.set()
            await coordinator.async_shutdown()
            await asyncio.gather(refresh, publication, return_exceptions=True)


async def test_default_readback_delay_uses_the_central_settle_policy(loaded):
    coordinator, _ = loaded
    with patch("custom_components.vestahome.coordinator.asyncio.sleep", new=AsyncMock()) as wait:
        await coordinator._wait_for_readback()
        wait.assert_awaited_once_with(15)


async def test_actual_entry_unload_drains_post_before_releasing_runtime(hass, loaded):
    coordinator, entry = loaded
    started, released = asyncio.Event(), asyncio.Event()

    async def send(*args, **kwargs):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            released.set()

    with patch(SEND, side_effect=send) as post:
        publication = asyncio.create_task(coordinator.async_publish(TARGET))
        await reached(started)
        try:
            assert await hass.config_entries.async_unload(entry.entry_id)
            with pytest.raises(asyncio.CancelledError):
                await publication
            assert released.is_set()
            assert coordinator.closed
            assert coordinator.publish_status is PublishStatus.UNCERTAIN
            assert entry.state is ConfigEntryState.NOT_LOADED
            assert not hasattr(entry, "runtime_data")
            assert not coordinator._verification_tasks
            assert post.await_count == 1
        finally:
            await coordinator.async_shutdown()
            await asyncio.gather(publication, return_exceptions=True)


@pytest.mark.parametrize("failure", [InvalidAuth(), CannotConnect()])
async def test_superseded_read_error_cannot_change_health_or_start_reauth(hass, loaded, failure):
    coordinator, _ = loaded
    started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def read(*args, product):
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            cancelled.set()
            await release.wait()
        raise failure

    with patch(VERIFY, side_effect=read), patch(SEND):
        refresh = asyncio.create_task(coordinator.async_refresh())
        await reached(started)
        publication = asyncio.create_task(coordinator.async_publish(TARGET))
        try:
            await reached(cancelled)
            release.set()
            await refresh
            await publication
            assert coordinator.last_update_success
            assert coordinator.data == BLANK
            assert not any(
                flow["context"].get("source") == "reauth"
                for flow in hass.config_entries.flow.async_progress()
            )
        finally:
            release.set()
            await coordinator.async_shutdown()
            await asyncio.gather(refresh, publication, return_exceptions=True)
