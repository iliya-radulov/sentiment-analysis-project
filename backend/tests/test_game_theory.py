from app.services.forecaster import model_probability
from app.services.game_theory import run_spatial_bargaining, solve_two_player_matrix


def test_spatial_bargaining_shifts_toward_dominant_coalition():
    actors = [
        {"name": "Heavy High", "position": 85.0, "leverage": 0.95, "salience": 0.95, "credibility": 0.9},
        {"name": "Medium High", "position": 75.0, "leverage": 0.70, "salience": 0.80, "credibility": 0.8},
        {"name": "Weak Low", "position": 15.0, "leverage": 0.25, "salience": 0.40, "credibility": 0.5},
    ]
    res = run_spatial_bargaining(actors, threshold=60.0, rounds=6)
    assert res["equilibrium_position"] > 70.0
    assert res["equilibrium_probability"] > 0.7
    assert len(res["rounds"]) == 7  # round 0..6
    # Weak low actor should move significantly toward the high coalition
    assert res["rounds"][-1]["positions"]["Weak Low"] > res["rounds"][0]["positions"]["Weak Low"]


def test_cheap_talk_credibility_reduces_influence():
    high_cred = [
        {"name": "Hawk", "position": 90.0, "leverage": 0.8, "salience": 0.8, "credibility": 0.95},
        {"name": "Dove", "position": 20.0, "leverage": 0.8, "salience": 0.8, "credibility": 0.95},
    ]
    low_cred_hawk = [
        {"name": "Hawk", "position": 90.0, "leverage": 0.8, "salience": 0.8, "credibility": 0.15},
        {"name": "Dove", "position": 20.0, "leverage": 0.8, "salience": 0.8, "credibility": 0.95},
    ]
    r1 = run_spatial_bargaining(high_cred, threshold=55.0)
    r2 = run_spatial_bargaining(low_cred_hawk, threshold=55.0)
    assert r2["equilibrium_position"] < r1["equilibrium_position"]


def test_two_player_matrix_outputs_valid_equilibria_and_bluff_alert():
    actors = [
        {"name": "Bluffer", "position": 85.0, "leverage": 0.8, "salience": 0.85, "credibility": 0.3},
        {"name": "Steady Rival", "position": 20.0, "leverage": 0.8, "salience": 0.8, "credibility": 0.85},
    ]
    game = solve_two_player_matrix(actors, equilibrium_pos=50.0)
    assert game is not None
    assert len(game["matrix"]) == 2
    assert game["cheap_talk_alert"] is not None
    assert "Bluffer" in game["cheap_talk_alert"]
    assert game["pure_equilibria"] or game["mixed_equilibrium"]


def _player(name, position, leverage):
    return {"name": name, "position": position, "leverage": leverage, "salience": 1.0, "credibility": 0.75}


def test_one_side_that_decides_alone_is_not_outvoted():
    """Real case: five players without a say pulled 'US keeps its own sanctions' down to 50%."""
    others = [_player(n, 17.5, 0.75) for n in ("Cuba", "China", "European Union", "Russia", "Mexico")]
    us, scenario = _player("United States", 82.5, 1.0), {"base_rate": 0.85}

    game = run_spatial_bargaining([us, *others], threshold=50)
    assert game["decider"]["names"] == ["United States"]
    assert game["equilibrium_probability"] < 0.5 < 0.85 < model_probability(scenario, game)

    # The president next to his country is the same side
    both = run_spatial_bargaining([us, _player("Donald Trump", 100, 1.0), *others], threshold=50)
    assert both["decider"]["names"] == ["United States", "Donald Trump"]


def test_bargaining_stays_when_nobody_or_both_sides_can_decide():
    weak = [_player("A", 80, 0.95), _player("B", 20, 0.5)]
    rivals = [_player("A", 80, 1.0), _player("B", 20, 1.0)]
    for actors in (weak, rivals):
        game = run_spatial_bargaining(actors, threshold=50)
        assert game["decider"] is None
        assert model_probability({"base_rate": 0.1}, game) == 0.75 * game["equilibrium_probability"] + 0.25 * 0.1
