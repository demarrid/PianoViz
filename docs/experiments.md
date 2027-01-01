# Studying recordings

This is off in every version that players get. It works only in the maintainer's own build, with recordings on their own PC ([Public and private builds](building.md#public-and-private-builds)).

* **Recordings** lists the recordings that were studied. **Hear it** plays the recording while the score follows. **Share in the performance** makes Expressive play after that pianist, and several recordings of one work can be mixed. **Follow recording** sets how closely. **Add a recording** or **Search my folder** finds out which piece and which bars a new file holds, even if it is only part of the score. When Vision is not sure it asks you.

The lid of a fitted sound is a guess, because a recording does not tell it for certain.

Original recordings are only ever read. Finding pieces and studying recordings needs the Python environment under `Saved/Omr` and FFmpeg. [Tools/Performance](../Tools/Performance/README.md) explains the training, the measurements and what the model does not do well.

A small neural network, also private, can rate the possible beat of every chord when Audiveris reads a PDF. One Viterbi search picks the time signature across the bars, and another picks the most probable rhythm inside each bar. Its training data does not allow every use, so players get the repair by rules instead.
