# SimulationCraft midnight b89849b9, Havoc single target. GPL-3.0.
# Excludes items, automatic attacks, movement to fragments and multi-target lines.
# Dash has no gcd.max while idle. A confirmed zero is below any positive multiple of it.
immolation_aura,if=talent.violent_transformation&talent.a_fire_inside&(cooldown.metamorphosis.up|cooldown.metamorphosis.remains<gcd.max*3)
metamorphosis,if=(!talent.chaotic_transformation|!cooldown.blade_dance.up&cooldown.eye_beam.remains>8)&!action.death_sweep.demonsurge_available&!action.annihilation.demonsurge_available
the_hunt,if=(!talent.eternal_hunt|cooldown.eye_beam.remains<10&cooldown.metamorphosis.remains>15|!cooldown.eye_beam.up&cooldown.metamorphosis.up|!hero_tree.felscarred)&!buff.reavers_glaive.up
# An explicitly ready Eye Beam has zero remaining, below any positive gcd.max * 0.3.
vengeful_retreat,use_off_gcd=1,if=gcd.remains<0.3&!cooldown.metamorphosis.up&(cooldown.eye_beam.up|cooldown.eye_beam.remains<gcd.max*0.3)&!buff.initiative.up|cooldown.metamorphosis.up&!cooldown.eye_beam.up&!cooldown.blade_dance.up&!buff.eternal_hunt.up
reavers_glaive,if=buff.rending_strike.down&buff.glaive_flurry.down
annihilation,if=buff.rending_strike.up&buff.glaive_flurry.down&debuff.reavers_mark.stack<2|buff.rending_strike.up&active_enemies>=2
essence_break,if=action.death_sweep.demonsurge_available|action.annihilation.demonsurge_available
death_sweep,if=debuff.essence_break.up|action.death_sweep.demonsurge_available
annihilation,if=debuff.essence_break.up|action.annihilation.demonsurge_available
immolation_aura,if=talent.a_fire_inside&talent.burning_wound&(charges=2|full_recharge_time=0|full_recharge_time<gcd.max*2)
abyssal_gaze,if=!action.death_sweep.demonsurge_available&!action.annihilation.demonsurge_available
eye_beam
immolation_aura,if=action.immolation_aura.demonsurge_available&buff.demonsurge.remains<gcd.max
felblade,if=buff.inertia_trigger.up
essence_break,if=cooldown.eye_beam.remains>4
death_sweep
blade_dance
annihilation
felblade,if=hero_tree.felscarred&fury<=100
chaos_strike
felblade
immolation_aura
