#include<stdio.h>
int main()
{
	int n,t[101],m,p[101],x[101],a=0,i;

	scanf("%d",&n);
	for(i=0;i<n;i++)
		scanf("%d",&t[i]);
	scanf("%d",&m);
	for(i=0;i<m;i++)
		scanf("%d%d",&p[i],&x[i]);

	for(i=0;i<n;i++)
		a+=t[i];
	for(i=0;i<m;i++)
		printf("%d\n",a-t[p[i]-1]+x[i]);
	return 0;
}