// Signed distance to a rounded bar in physical units.
float2 p = World.xz-Layout.xy;
float2 size = float2(Phase,Layout.z);
float radius = min(Phase*.52,Layout.z);
float2 q = abs(p)-size+radius+.35;
float edge = radius-length(max(q,0))-min(max(q.x,q.y),0);
float u = p.x/max(Phase,.1);
float rim = exp2(-2.3*abs(edge-1.2));
float shine = exp2(-12*abs(u+.58));
float3 pigment = pow(saturate(Tint.rgb),1.55);
float3 body = pigment*(.68-.24*u+.48*shine);
float3 color = body + rim*(pigment*1.65+.32) + .055*shine;
// Keep a dark hairline between neighboring notes in dense chords.
color *= .09+.91*smoothstep(.15,1.04,edge);
return float4(color,Strength*smoothstep(-.52,.22,edge));
