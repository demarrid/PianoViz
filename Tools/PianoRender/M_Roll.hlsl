// Lane boundaries before C and F, measured from the left edge of A0.
float lane = (World.x - Layout.x) / Layout.z;
float h = max(0,World.z-Layout.y);
float octave = abs(frac((lane-2)/7+.5)-.5)*7*Layout.z;
float group = abs(frac((lane-5)/7+.5)-.5)*7*Layout.z;
float fade = exp2(-h/510);
float3 base = float3(.003,.005,.010) + float3(.006,.009,.015)*fade*fade;
float guides = .028*(1-smoothstep(.2,1,octave)) + .013*(1-smoothstep(.1,.85,group));
base += Strength*guides*float3(.65,.79,1)*fade;
base += float3(.12,.23,.40)*(.18*exp2(-h/6)+.85*(1-smoothstep(1,2,h)));
return float4(base,1);
